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
    Regla específica para el mercado "Team1 Win".
    De los botones encontrados (sub_buttons), se escoge siempre el primero (el de la izquierda).
    Si no hay botones, retorna None.
    """
    if not sub_buttons:
        return None
        
    # Retornamos solo el primer botón de las cuotas
    return sub_buttons[0]

