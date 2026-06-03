import time
import random
import ctypes
from ctypes import wintypes

# Definiciones para Windows API (para comprobar posición del ratón)
user32 = ctypes.windll.user32
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def obtener_target(sub_buttons):
    """
    Regla específica para el mercado "Team2 Win".
    De los botones encontrados (sub_buttons), se escoge siempre el último (el de más a la derecha).
    Si no hay botones, retorna None.
    """
    if not sub_buttons:
        return None
        
    # Retornamos siempre el último botón de las cuotas (el de más a la derecha)
    return sub_buttons[-1]
