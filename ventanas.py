"""
CONTROL DE VENTANAS de MARK 2.

Minimiza, maximiza, restaura, cierra o trae al frente ventanas de Windows,
buscandolas por el nombre de la app o del titulo (con tolerancia a como lo
escriba el dictado).

El cierre usa WM_CLOSE, el cierre NORMAL de Windows: la app puede preguntar si
guardar. Nunca fuerza el cierre ni mata procesos, para no perder datos.
"""
import ctypes
import ctypes.wintypes as wt
import difflib
import os
import re
import unicodedata

user32 = ctypes.windll.user32

SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
WM_CLOSE = 0x0010
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
DWMWA_CLOAKED = 14
VK_MENU = 0x12

_MI_PID = os.getpid()
_EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

_CLASES_IGNORAR = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Button", "DV2ControlHost",
    "MSCTFIME UI", "IME", "Windows.UI.Core.CoreWindow", "TopLevelWindowForOverflowXamlIsland",
    "Xaml_WindowedPopupClass",
}

# Como suele nombrar el usuario cada app -> nombre del proceso (.exe sin extension)
_ALIAS = {
    "chrome": ("navegador", "google", "google chrome", "chrome"),
    "msedge": ("edge", "microsoft edge"),
    "firefox": ("firefox", "mozilla"),
    "explorer": ("explorador", "explorador de archivos", "archivos",
                 "carpeta", "carpetas", "ventana de archivos"),
    "notepad": ("bloc de notas", "blocs de notas", "notas", "notepad"),
    "code": ("vs code", "visual studio code", "editor de codigo"),
    "spotify": ("spotify",),
    "winword": ("word", "microsoft word"),
    "excel": ("excel", "microsoft excel"),
    "powerpnt": ("power point", "powerpoint"),
    "whatsapp": ("whatsapp",),
    "telegram": ("telegram",),
    "discord": ("discord",),
    "calculator": ("calculadora",),
    "photos": ("fotos", "visor de fotos"),
    "vlc": ("vlc", "reproductor de video"),
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def _texto(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def _clase(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _pid(hwnd) -> int:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _proceso(hwnd) -> str:
    try:
        import psutil
        return psutil.Process(_pid(hwnd)).name().lower().replace(".exe", "")
    except Exception:
        return ""


def _cloaked(hwnd) -> bool:
    """Ventana fantasma de UWP/DWM: existe pero no se ve. Se descarta."""
    val = wt.DWORD()
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        return False
    return bool(val.value)


def _ventanas():
    """Todas las ventanas reales del usuario (con barra de titulo y visibles)."""
    out = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        titulo = _texto(hwnd)
        if not titulo:
            return True
        if _clase(hwnd) in _CLASES_IGNORAR:
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        if _cloaked(hwnd):
            return True
        out.append(hwnd)
        return True

    user32.EnumWindows(_EnumProc(cb), 0)
    return out


def _score(objetivo_n: str, hwnd) -> float:
    """0 = no es esa ventana; hasta 1 = coincidencia clara."""
    if not objetivo_n:
        return 0.0
    t = _norm(_texto(hwnd))
    p = _norm(_proceso(hwnd))
    mejor = 0.0

    if objetivo_n in t:
        mejor = max(mejor, 0.9)
    if p and (objetivo_n in p or p in objetivo_n):
        mejor = max(mejor, 0.95)

    for w in re.split(r"[\s\-_|:.,]+", t):
        if len(w) < 3:
            continue
        r = difflib.SequenceMatcher(None, objetivo_n, w).ratio()
        if r >= 0.80:
            mejor = max(mejor, r)

    for exe, claves in _ALIAS.items():
        if any(k == objetivo_n or k in objetivo_n for k in claves):
            if exe in p or exe in t:
                mejor = max(mejor, 0.97)

    return mejor


def _aplicar(hwnd, accion: str):
    if accion == "minimizar":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    elif accion == "maximizar":
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    elif accion == "restaurar":
        user32.ShowWindow(hwnd, SW_RESTORE)
    elif accion == "enfocar":
        user32.ShowWindow(hwnd, SW_RESTORE)
        # Windows bloquea traer ventanas al frente salvo tras input del usuario;
        # un toque de ALT desbloquea SetForegroundWindow.
        user32.keybd_event(VK_MENU, 0, 0, 0)
        user32.keybd_event(VK_MENU, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)
    elif accion == "cerrar":
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


_ACCIONES = {"minimizar", "maximizar", "restaurar", "enfocar", "cerrar"}
_SINONIMOS = {
    "minimiza": "minimizar", "minimizame": "minimizar", "oculta": "minimizar",
    "esconde": "minimizar", "baja": "minimizar", "guarda": "minimizar",
    "maximiza": "maximizar", "agranda": "maximizar", "pantalla completa": "maximizar",
    "restaura": "restaurar", "devuelve": "restaurar",
    "cierra": "cerrar", "cerra": "cerrar", "quita": "cerrar", "saca": "cerrar",
    "enfoca": "enfocar", "trae": "enfocar", "traeme": "enfocar", "ve": "enfocar",
    "muestrame": "enfocar", "cambia": "enfocar", "pasa": "enfocar",
    "abre": "enfocar", "activa": "enfocar",
}
_TODO = {"todo", "todas", "todas las ventanas", "las ventanas", "ventanas",
         "escritorio", "el escritorio"}
_ESTO = {"esto", "esta", "esta ventana", "la ventana", "esta de aca",
         "la de adelante", "la de delante", "actual"}

_ETIQUETA = {"minimizar": "Minimicé", "maximizar": "Maximicé",
             "restaurar": "Restauré", "enfocar": "Traje al frente",
             "cerrar": "Cerré"}


def control_ventana(accion: str, objetivo: str = "") -> str:
    """Ejecuta una accion (minimizar/maximizar/restaurar/enfocar/cerrar) sobre
    una ventana. `objetivo` vacio, 'esto' o 'todo' tienen significado especial."""
    a = _norm(accion)
    a = a if a in _ACCIONES else _SINONIMOS.get(a, "")
    if not a:
        return ("No entendi la accion. Puedo minimizar, maximizar, restaurar, "
                "enfocar o cerrar ventanas.")

    obj_n = _norm(objetivo)

    # "minimiza tu pantalla / minimizate" -> es la PROPIA ventana de Jarvis,
    # que se controla aparte (pywebview), no con las funciones de aca.
    if obj_n in ("jarvis", "tu pantalla", "tu ventana", "la pantalla",
                 "tu interfaz", "la interfaz", "tu") and a in (
                 "minimizar", "ocultar", "cerrar", "restaurar"):
        try:
            import tools
            if tools._pantalla_propia:
                destino = "ocultar" if a in ("ocultar", "cerrar") else \
                          ("mostrar" if a == "restaurar" else "minimizar")
                if tools._pantalla_propia(destino):
                    return "Hecho, me quito de la pantalla." if destino != "mostrar" \
                        else "Aqui estoy."
        except Exception:
            pass

    # "minimiza / cierra ESTO" -> la ventana que esta delante
    if obj_n in _ESTO or (not obj_n and a in ("minimizar", "maximizar",
                                              "restaurar", "cerrar")):
        hwnd = user32.GetForegroundWindow()
        if hwnd and _pid(hwnd) != _MI_PID and _texto(hwnd):
            _aplicar(hwnd, a)
            return f"{_ETIQUETA[a]} la ventana de {_texto(hwnd)[:40]}."
        # si la de delante es la propia de Jarvis, busca la ultima real
        otras = [h for h in _ventanas() if _pid(h) != _MI_PID]
        if otras:
            _aplicar(otras[0], a)
            return f"{_ETIQUETA[a]} la ventana de {_texto(otras[0])[:40]}."
        return "No veo ninguna otra ventana abierta."

    # "minimiza TODO" -> mostrar el escritorio
    if obj_n in _TODO:
        if a == "minimizar":
            n = 0
            for h in _ventanas():
                if _pid(h) != _MI_PID:
                    user32.ShowWindow(h, SW_MINIMIZE)
                    n += 1
            return f"Listo, escritorio a la vista. Minimicé {n} ventana(s)."
        if a == "cerrar":
            return ("Prefiero no cerrar todo de golpe, señor. Dígame qué "
                    "ventana en concreto.")
        return f"Dígame qué ventana quiere {a}."

    # buscar la ventana por nombre
    cand = []
    for h in _ventanas():
        if _pid(h) == _MI_PID:
            continue
        s = _score(obj_n, h)
        if s > 0:
            cand.append((s, h))
    if not cand:
        return f"No veo ninguna ventana de '{objetivo}' abierta."
    cand.sort(key=lambda x: -x[0])

    # con minimizar/cerrar, si hay varias del mismo programa, van todas
    if a in ("minimizar", "cerrar"):
        elegidas = [h for s, h in cand if s >= 0.7] or [cand[0][1]]
    else:
        elegidas = [cand[0][1]]

    titulos = []
    for h in elegidas[:6]:
        _aplicar(h, a)
        if _texto(h):
            titulos.append(_texto(h)[:38])
    return f"{_ETIQUETA[a]}: {', '.join(dict.fromkeys(titulos)) or objetivo}."


def minimizar_todo() -> str:
    """Muestra el escritorio: minimiza todas las ventanas."""
    n = 0
    for h in _ventanas():
        if _pid(h) != _MI_PID:
            user32.ShowWindow(h, SW_MINIMIZE)
            n += 1
    return f"Escritorio a la vista, señor ({n} ventana(s) minimizadas)."


def listar_ventanas() -> str:
    """Dice qué ventanas hay abiertas ahora."""
    ts = [t for t in (_texto(h) for h in _ventanas() if _pid(h) != _MI_PID) if t]
    ts = list(dict.fromkeys(ts))
    if not ts:
        return "No veo ventanas abiertas."
    return "Ventanas abiertas: " + "; ".join(ts[:15])
