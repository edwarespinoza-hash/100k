import json
import time
from pathlib import Path
# Tracking en memoria de oportunidades activas
# id_oportunidad -> {"opp": dict, "start_time": float}
_active_opportunities = {}
is_paused = True

def load_json_list(filepath):
    if not filepath.exists():
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

def save_json_list(filepath, data):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def _save_to_disk(opp, duration):
    global is_paused
    if is_paused:
        return

    canal = opp.get("canal")
    deporte = str(opp.get("deporte", "unknown")).lower()
    leg_1 = opp.get("leg_1")
    leg_2 = opp.get("leg_2")
    
    if not canal or not leg_1 or not leg_2:
        return
        
    duration = round(duration, 1)
    
    # Cada surebet tiene 2 legs, guardamos un registro desde la perspectiva de cada casa
    for current_leg, other_leg in [(leg_1, leg_2), (leg_2, leg_1)]:
        bookie = str(current_leg.get("bookie", "")).lower()
        if not bookie:
            continue
            
        otra_casa = str(other_leg.get("bookie", "")).lower()
        evento = current_leg.get("evento", "")
        mercado = current_leg.get("mercado", "")
        cuota = current_leg.get("cuota", 0)
        
        if not mercado:
            continue # Ignorar vacios
            
        entry = {
            "canal": canal,
            "otra_casa": otra_casa,
            "evento": evento,
            "mercado": mercado,
            "cuota": cuota,
            "tiempo_activo_seg": duration
        }
        
        folder = Path(f"d:/100k/study_data/{bookie}")
        folder.mkdir(parents=True, exist_ok=True)
        file_path = folder / f"{deporte}.json"
        
        existing = load_json_list(file_path)
        existing.append(entry)
        save_json_list(file_path, existing)

def sync_opportunities(all_current):
    """
    Se invoca periódicamente con la lista completa de oportunidades actuales.
    Compara con el tracking interno para detectar cuáles desaparecieron y medir su tiempo.
    """
    global _active_opportunities
    current_time = time.time()
    current_ids = set()
    
    # 1. Actualizar las que entraron
    for opp in all_current:
        opp_id = opp.get("id_oportunidad")
        if not opp_id:
            continue
        current_ids.add(opp_id)
        
        if opp_id not in _active_opportunities:
            _active_opportunities[opp_id] = {
                "opp": opp,
                "start_time": current_time
            }
            
    # 2. Detectar cuáles desaparecieron (estaban en memoria pero ya no están en all_current)
    disappeared_ids = []
    for opp_id in _active_opportunities.keys():
        if opp_id not in current_ids:
            disappeared_ids.append(opp_id)
            
    # 3. Guardar en disco y remover de la memoria las desaparecidas
    for opp_id in disappeared_ids:
        data = _active_opportunities.pop(opp_id)
        duration = current_time - data["start_time"]
        _save_to_disk(data["opp"], duration)

if __name__ == "__main__":
    print("El extractor de estudio ahora corre integrado dentro de ws_interceptor.py")

def build_study_results():
    results = {"live": {}, "prematch": {}}
    base_dir = Path("d:/100k/study_data")
    if not base_dir.exists():
        return results
    for bookie_dir in base_dir.iterdir():
        if not bookie_dir.is_dir(): continue
        bookie1 = bookie_dir.name
        for file in bookie_dir.glob("*.json"):
            deporte = file.stem
            try:
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except:
                continue
            for entry in data:
                canal = entry.get("canal", "unknown")
                if canal not in results: results[canal] = {}
                bookie2 = entry.get("otra_casa")
                if not bookie2: continue
                
                if "pinnacle" not in [bookie1, bookie2]: continue
                
                deporte_lower = deporte.lower()
                if deporte_lower not in ["baseball", "basketball", "soccer", "tennis"]: continue

                # Sort bookies to create a consistent pair key
                pair = tuple(sorted([bookie1, bookie2]))
                pair_str = f"{pair[0]} - {pair[1]}"
                
                if pair_str not in results[canal]:
                    results[canal][pair_str] = {"durations": [], "by_sport": {}}
                
                duration = entry.get("tiempo_activo_seg", 0)
                results[canal][pair_str]["durations"].append(duration)
                
                if deporte_lower not in results[canal][pair_str]["by_sport"]:
                    results[canal][pair_str]["by_sport"][deporte_lower] = []
                results[canal][pair_str]["by_sport"][deporte_lower].append(duration)
            
    # Now aggregate stats
    agg_results = {"live": {}, "prematch": {}}
    for canal in ["live", "prematch"]:
        if canal not in results: continue
        for pair_str, pdata in results[canal].items():
            durations = pdata["durations"]
            if not durations: continue
            avg_all = sum(durations) / len(durations)
            
            sport_avg = {}
            for sport, s_durations in pdata["by_sport"].items():
                sport_avg[sport] = {
                    "avg": sum(s_durations) / len(s_durations),
                    "count": len(s_durations),
                    "durations": s_durations # Agregado para el histograma por deporte
                }
                
            agg_results[canal][pair_str] = {
                "avg_all": avg_all,
                "durations": durations, # Mantener global por si acaso
                "sport_avg": sport_avg
            }
            
    return agg_results
