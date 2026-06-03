import datetime
def log_debug(msg):
    try:
        with open(r"d:\100k\calibracion\debug_reglas.txt", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\n")
    except:
        pass
