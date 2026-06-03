import codecs
with codecs.open('executors/tinbet.py', 'r', encoding='utf-8') as f:
    content = f.read()

idx = content.find('# ════════════════════════════════════════════')

if idx != -1:
    idx2 = content.find('    def _esperar_done', idx)
    if idx2 != -1:
        new_text = '''# ══════════════════════════════════════════════════════════════════════════════
#  SISTEMA DE VISIÓN — apuntar_a_cuota()
# ══════════════════════════════════════════════════════════════════════════════

import ctypes
from ctypes import wintypes
user32 = ctypes.windll.user32
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

async def scroll_con_arduino(
    ser,
    elem_y: float,
    elem_h: float,
    viewport_h: float,
    container_bbox: dict = None,
    handshake_timeout: float = 5.0,
    px_por_tick: int = 100,
) -> int:
    center_y = elem_y + elem_h / 2.0
    target_y  = viewport_h * 0.35

    if center_y <= target_y:
        return 0

    pixels_to_scroll = center_y - target_y
    ticks_needed = int(pixels_to_scroll / px_por_tick) + 1
    ticks_needed = min(ticks_needed, 30)

    log(f"[TINBET][SCROLL] centro_y={center_y:.0f} target_y={target_y:.0f} | ticks={ticks_needed}")

'''
        content = content[:idx] + new_text + content[idx2:]
        with codecs.open('executors/tinbet.py', 'w', encoding='utf-8') as f:
            f.write(content)
        print('Header restored!')
    else:
        print('idx2 not found')
else:
    print('idx not found')
