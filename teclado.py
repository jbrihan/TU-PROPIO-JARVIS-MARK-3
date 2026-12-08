"""
TECLADO y MOUSE de MARK 2.

Deja que Jarvis escriba texto, pulse combinaciones de teclas y maneje el mouse,
como si el usuario lo hiciera. Usa SendInput / mouse_event de Windows por
ctypes: no necesita librerias extra.

OJO: escribe y hace clic en la ventana que tenga el foco en ese momento. Para
escribir en un programa concreto, primero se lo enfoca (ver `escribir_texto`,
parametro `ventana`).
"""
import ctypes
import re
import time
import unicodedata
from ctypes import wintypes

user32 = ctypes.windll.user32

# ---------- estructuras para SendInput ----------
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800

wintypes.ULONG_PTR = wintypes.WPARAM


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", wintypes.ULONG_PTR)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", wintypes.ULONG_PTR)]


class _UNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]


def _send(*inputs):
    n = len(inputs)
    arr = (_INPUT * n)(*inputs)
    user32.SendInput(n, arr, ctypes.sizeof(_INPUT))


def _ki(vk=0, scan=0, flags=0):
    return _INPUT(type=INPUT_KEYBOARD,
                 u=_UNION(ki=_KEYBDINPUT(vk, scan, flags, 0, 0)))


def _tecla_unicode(ch: str):
    code = ord(ch)
    return (_ki(scan=code, flags=KEYEVENTF_UNICODE),
            _ki(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))


def _vk_down(vk, ext=False):
    _send(_ki(vk=vk, flags=KEYEVENTF_EXTENDEDKEY if ext else 0))


def _vk_up(vk, ext=False):
    f = KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if ext else 0)
    _send(_ki(vk=vk, flags=f))


# ---------- nombres de teclas ----------
_VK = {
    "enter": 0x0D, "intro": 0x0D, "return": 0x0D,
    "tab": 0x09, "tabulador": 0x09,
    "esc": 0x1B, "escape": 0x1B,
    "espacio": 0x20, "space": 0x20, "barra espaciadora": 0x20,
    "backspace": 0x08, "retroceso": 0x08,
    "supr": 0x2E, "suprimir": 0x2E, "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D, "insertar": 0x2D,
    "inicio": 0x24, "home": 0x24, "fin": 0x23, "end": 0x23,
    "repag": 0x21, "avpag": 0x22, "pageup": 0x21, "pagedown": 0x22,
    "arriba": 0x26, "abajo": 0x28, "izquierda": 0x25, "derecha": 0x27,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "ctrl": 0x11, "control": 0x11,
    "alt": 0x12, "altgr": 0x12,
    "shift": 0x10, "mayus": 0x10, "mayús": 0x10,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B,
    "capslock": 0x14, "bloqmayus": 0x14,
    "printscreen": 0x2C, "imprpant": 0x2C,
}
for _i in range(1, 13):
    _VK[f"f{_i}"] = 0x70 + (_i - 1)

_ALIAS_TECLA = {
    "controll": "ctrl", "contol": "ctrl", "borrar": "backspace",
    "suprimir": "supr", "flecha": "", "tecla": "", "más": "+", "mas": "+",
}

# Teclas que necesitan el flag "extendida" para funcionar bien.
_EXT = {0x26, 0x28, 0x25, 0x27, 0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x5B}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


# ---------- portapapeles (pywin32) ----------
def _leer_portapapeles():
    try:
        import win32clipboard as w
        w.OpenClipboard()
        try:
            if w.IsClipboardFormatAvailable(w.CF_UNICODETEXT):
                return w.GetClipboardData(w.CF_UNICODETEXT)
        finally:
            w.CloseClipboard()
    except Exception:
        pass
    return None


def _escribir_portapapeles(texto: str) -> bool:
    try:
        import win32clipboard as w
        for _ in range(3):
            try:
                w.OpenClipboard()
                w.EmptyClipboard()
                w.SetClipboardData(w.CF_UNICODETEXT, texto)
                w.CloseClipboard()
                return True
            except Exception:
                time.sleep(0.05)
    except Exception:
        pass
    return False


# ================= ACCIONES =================

def escribir_texto(texto: str, ventana: str = "", modo: str = "auto") -> str:
    """Escribe `texto` en la ventana con foco.

    `ventana`: si se indica, primero enfoca esa ventana.
    `modo`: 'auto'/'pegar' usa el portapapeles (rapido, admite acentos y saltos
    de linea); 'tecla' teclea caracter por caracter (para apps que bloquean el
    pegado).
    """
    texto = texto or ""
    if not texto:
        return "No me dijo qué escribir."

    if ventana:
        try:
            import ventanas
            ventanas.control_ventana("enfocar", ventana)
            time.sleep(0.3)
        except Exception:
            pass

    if _norm(modo) in ("auto", "pegar", "portapapeles"):
        previo = _leer_portapapeles()
        if _escribir_portapapeles(texto):
            time.sleep(0.05)
            pulsar_teclas("ctrl+v")
            time.sleep(0.15)
            if previo is not None:
                time.sleep(0.1)
                _escribir_portapapeles(previo)
            corto = texto if len(texto) <= 60 else texto[:60] + "…"
            return f"Escrito: {corto}"

    # Fallback: caracter por caracter
    for ch in texto:
        if ch == "\n":
            _vk_down(0x0D); _vk_up(0x0D)
        elif ch == "\t":
            _vk_down(0x09); _vk_up(0x09)
        else:
            _send(*_tecla_unicode(ch))
        time.sleep(0.004)
    corto = texto if len(texto) <= 60 else texto[:60] + "…"
    return f"Escrito: {corto}"


def pulsar_teclas(teclas: str) -> str:
    """Pulsa una tecla o combinacion: 'enter', 'ctrl+c', 'alt+tab',
    'ctrl shift s', 'win d', 'flecha abajo'..."""
    s = _norm(teclas)
    for basura in ("presiona ", "presionar ", "pulsa ", "pulsar ", "aprieta ",
                   "apreta ", "oprime ", "manten ", "teclas ", "tecla ",
                   "la tecla ", "el "):
        s = s.replace(basura, " ")
    s = s.replace(" mas ", "+").strip()
    partes = [p for p in re.split(r"[+\s]+", s) if p]
    partes = [_ALIAS_TECLA.get(p, p) for p in partes if _ALIAS_TECLA.get(p, p)]
    if not partes:
        return "No entendí qué teclas pulsar."

    seq = []
    for p in partes:
        vk = _VK.get(p)
        if vk is None and len(p) == 1 and p.isalnum():
            vk = ord(p.upper())
        if vk is None:
            return f"No conozco la tecla '{p}'."
        seq.append((p, vk))

    *mods, (nombre_ppal, vk_ppal) = seq
    for _, vk in mods:
        _vk_down(vk, vk in _EXT)
    time.sleep(0.01)
    _vk_down(vk_ppal, vk_ppal in _EXT)
    time.sleep(0.02)
    _vk_up(vk_ppal, vk_ppal in _EXT)
    for _, vk in reversed(mods):
        _vk_up(vk, vk in _EXT)
    return "Pulsé " + " + ".join(p for p, _ in seq) + "."


def mouse(accion: str, x: int = None, y: int = None) -> str:
    """Maneja el mouse. `accion`: 'clic', 'doble clic', 'clic derecho',
    'clic central', 'scroll arriba', 'scroll abajo', 'mover'.
    `x`,`y`: si se dan, primero lleva el puntero ahi."""
    a = _norm(accion)

    if x is not None and y is not None:
        try:
            user32.SetCursorPos(int(x), int(y))
            time.sleep(0.04)
        except Exception:
            pass
        if a in ("mover", "move", "lleva", "llevar", "posiciona", ""):
            return f"Puntero en {int(x)}, {int(y)}."

    if any(k in a for k in ("scroll", "rueda", "desplaz")):
        pasos = 3
        delta = 120 * pasos
        if any(k in a for k in ("abajo", "down", "baja")):
            delta = -delta
        try:
            user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        except Exception:
            pass
        return "Listo."

    doble = "doble" in a or "double" in a
    if any(k in a for k in ("derech", "right", "secundario", "contextual")):
        dn, up, nom = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, "clic derecho"
    elif any(k in a for k in ("medio", "central", "middle")):
        dn, up, nom = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, "clic central"
    else:
        dn, up, nom = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, "clic"

    for _ in range(2 if doble else 1):
        user32.mouse_event(dn, 0, 0, 0, 0)
        user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.05)
    return f"Hecho: {'doble ' if doble else ''}{nom}."
