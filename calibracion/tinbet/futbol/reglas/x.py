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
    Regla específica para el mercado "X" (Empate).
    De los 3 botones encontrados (sub_buttons), se escoge siempre el del medio (el segundo).
    Si no hay suficientes botones, retorna None.
    """
    if not sub_buttons or len(sub_buttons) < 2:
        return None
        
    # Retornamos el botón del medio (índice 1)
    return sub_buttons[1]
