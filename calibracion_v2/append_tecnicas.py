import os

code = """
def activar_ventana_al_frente(title_substring: str, class_name: str = "Chrome_WidgetWin_1") -> bool:
    import ctypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    found_hwnd = ctypes.c_void_p(0)
    search_lower = title_substring.lower()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls_buf, 256)
        if class_name.lower() not in cls_buf.value.lower():
            return True 
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if search_lower in buf.value.lower():
                found_hwnd.value = hwnd
                return False
        return True

    user32.EnumWindows(enum_callback, 0)
    hwnd = found_hwnd.value
    if not hwnd: 
        # Fallback sin filtro de clase
        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_callback_any(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd): return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if search_lower in buf.value.lower():
                    found_hwnd.value = hwnd
                    return False
            return True
        user32.EnumWindows(enum_callback_any, 0)
        hwnd = found_hwnd.value
        
    if not hwnd: return False

    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    kernel32.Sleep(50)

    fg_hwnd = user32.GetForegroundWindow()
    fg_tid  = user32.GetWindowThreadProcessId(fg_hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()

    user32.AttachThreadInput(fg_tid, cur_tid, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    user32.AttachThreadInput(fg_tid, cur_tid, False)

    kernel32.Sleep(50)
    if user32.GetForegroundWindow() == hwnd: return True

    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return True
"""

target = r"d:\100k\calibracion_v2\tinbet\tecnicas.py"
with open(target, "a", encoding="utf-8") as f:
    f.write("\n" + code + "\n")

print("Función inyectada al final de tecnicas.py")
