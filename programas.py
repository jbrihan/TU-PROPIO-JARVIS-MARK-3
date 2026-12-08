"""
LANZADOR DE PROGRAMAS Y JUEGOS de MARK 2.

`abrir_programa` resuelve el nombre hablado ('steam', 'photoshop', 'dota',
'fl studio') a algo ejecutable, buscando en este orden:
  1. atajos rapidos del sistema (calculadora, bloc de notas, cmd...)
  2. juegos de Steam instalados   -> steam://rungameid/<appid>
  3. accesos directos del Menu Inicio (.lnk)
  4. 'App Paths' del registro de Windows (chrome.exe, etc.)
  5. tal cual, por si esta en el PATH

El emparejado del nombre reutiliza la busqueda tolerante de archivos.py
(ignora relleno, aguanta que falte/sobre una letra, etc.).
"""
import difflib
import os
import re
import subprocess
import time

from archivos import _normalizar, _tokens, _puntaje

_ATAJOS = {
    "calculadora": "calc", "calc": "calc",
    "bloc de notas": "notepad", "notas": "notepad", "notepad": "notepad",
    "paint": "mspaint", "dibujo": "mspaint",
    "cmd": "cmd", "consola": "cmd", "simbolo del sistema": "cmd",
    "powershell": "powershell",
    "explorador": "explorer", "administrador de tareas": "taskmgr",
    "panel de control": "control", "configuracion": "ms-settings:",
    "ajustes": "ms-settings:", "registro": "regedit",
    "navegador": "start chrome",
}

# Acceso directo cuyo nombre contiene alguno de estos: no es un programa,
# es su desinstalador o su ayuda. Fuera del indice.
_LNK_IGNORAR = ("uninstall", "desinstalar", "ayuda winrar", "help", "manual",
                "documentation", "documentacion", "release notes", "readme",
                "website", "sitio web", "what's new", "que hay de nuevo",
                "more...", "mas...", "eula", "licencia", "changelog",
                "online documentation", "manuals")

_RELLENO = {"programa", "programas", "aplicacion", "aplicacion", "app", "juego",
            "el", "la", "los", "las", "de", "del", "mi", "abre", "abrir",
            "ejecuta", "ejecutar", "lanza", "lanzar", "inicia", "iniciar",
            "arranca", "corre"}

_cache = {"lnk": None, "steam": None, "reg": None, "t": 0.0}


def _indice_lnk():
    bases = [
        os.path.join(os.environ.get("APPDATA", ""),
                     r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("ProgramData", ""),
                     r"Microsoft\Windows\Start Menu\Programs"),
    ]
    items = []
    for base in bases:
        if not os.path.isdir(base):
            continue
        for raiz, _dirs, files in os.walk(base):
            for f in files:
                if not f.lower().endswith(".lnk"):
                    continue
                nombre = f[:-4]
                if any(x in nombre.lower() for x in _LNK_IGNORAR):
                    continue
                items.append((nombre, os.path.join(raiz, f)))
    return items


def _juegos_steam():
    raices = []
    for p in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam",
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Steam")):
        base = os.path.join(p, "steamapps")
        vdf = os.path.join(base, "libraryfolders.vdf")
        if os.path.isdir(base) and base not in raices:
            raices.append(base)
        if os.path.isfile(vdf):
            try:
                txt = open(vdf, encoding="utf-8", errors="ignore").read()
                for m in re.finditer(r'"path"\s*"([^"]+)"', txt):
                    lib = os.path.join(m.group(1).replace("\\\\", "\\"),
                                       "steamapps")
                    if os.path.isdir(lib) and lib not in raices:
                        raices.append(lib)
            except Exception:
                pass
    juegos, vistos = [], set()
    for lib in raices:
        try:
            for f in os.listdir(lib):
                if not (f.startswith("appmanifest_") and f.endswith(".acf")):
                    continue
                txt = open(os.path.join(lib, f), encoding="utf-8",
                           errors="ignore").read()
                aid = re.search(r'"appid"\s*"(\d+)"', txt)
                nom = re.search(r'"name"\s*"([^"]+)"', txt)
                if aid and nom and aid.group(1) not in vistos:
                    n = nom.group(1)
                    if "redistributab" in n.lower() or "steamworks" in n.lower():
                        continue
                    vistos.add(aid.group(1))
                    juegos.append((n, aid.group(1)))
        except Exception:
            pass
    return juegos


def _apps_registro():
    import winreg
    out = {}
    ramas = [
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_CURRENT_USER,
         r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
    ]
    for hive, sub in ramas:
        try:
            k = winreg.OpenKey(hive, sub)
        except Exception:
            continue
        i = 0
        while True:
            try:
                nombre = winreg.EnumKey(k, i)
                i += 1
            except OSError:
                break
            try:
                sk = winreg.OpenKey(k, nombre)
                ruta, _ = winreg.QueryValueEx(sk, None)
                ruta = os.path.expandvars((ruta or "").strip().strip('"'))
                if ruta and os.path.isfile(ruta):
                    out[nombre.lower()] = ruta
            except Exception:
                pass
    return out


def _refrescar():
    if _cache["lnk"] is None or time.time() - _cache["t"] > 120:
        _cache["lnk"] = _indice_lnk()
        _cache["steam"] = _juegos_steam()
        try:
            _cache["reg"] = _apps_registro()
        except Exception:
            _cache["reg"] = {}
        _cache["t"] = time.time()


def _tokens_prog(nombre: str):
    t = [x for x in _tokens(nombre) if x not in _RELLENO]
    return t or _tokens(nombre)


def _match_fuerte(nombre: str, tokens: list) -> bool:
    """True si alguna palabra pedida (>=3 letras) aparece de verdad en el
    nombre (substring o casi-igual), no solo por parecido fonetico lejano.
    Evita que 'xyz' o 'no existe' peguen con 'System Information'."""
    n = _normalizar(nombre)
    palabras = [w for w in re.split(r"[\s._\-()]+", n) if w]
    for t in tokens:
        if len(t) < 3:
            continue
        if t in n:
            return True
        for w in palabras:
            if len(w) >= 3 and difflib.SequenceMatcher(None, t, w).ratio() >= 0.86:
                return True
    return False


def _mejor(candidatos, tokens, key):
    mejor, mp = None, 0
    for c in candidatos:
        nombre = key(c)
        p = _puntaje(nombre, tokens)
        if p > mp and _match_fuerte(nombre, tokens):
            mejor, mp = c, p
    return mejor, mp


def abrir_programa(nombre: str) -> str:
    """Abre un programa, app o juego por su nombre hablado."""
    n = (nombre or "").strip()
    if not n:
        return "Dígame qué programa abrir."
    bajo = _normalizar(n)

    for clave, cmd in _ATAJOS.items():
        if bajo == clave or bajo.replace(" ", "") == clave.replace(" ", ""):
            try:
                subprocess.Popen(cmd, shell=True)
                return f"Abriendo {n}."
            except Exception:
                break

    _refrescar()
    tokens = _tokens_prog(n)

    juego, pj = _mejor(_cache["steam"], tokens, key=lambda x: x[0])
    lnk, pl = _mejor(_cache["lnk"], tokens, key=lambda x: x[0])
    reg, pr = _mejor(list(_cache["reg"].items()), tokens,
                     key=lambda x: x[0].replace(".exe", ""))

    UMBRAL = 35        # por debajo de esto la "coincidencia" es ruido
    opciones = []
    if juego and pj >= UMBRAL:
        opciones.append((pj + 4, "steam", juego))     # sesgo leve a juegos
    if lnk and pl >= UMBRAL:
        opciones.append((pl + 2, "lnk", lnk))
    if reg and pr >= UMBRAL:
        opciones.append((pr, "reg", reg))

    if opciones:
        opciones.sort(key=lambda x: -x[0])
        _, tipo, dato = opciones[0]
        try:
            if tipo == "steam":
                os.startfile(f"steam://rungameid/{dato[1]}")
                return f"Lanzando {dato[0]} en Steam, señor."
            if tipo == "lnk":
                os.startfile(dato[1])
                return f"Abriendo {dato[0]}."
            subprocess.Popen([dato[1]])
            return f"Abriendo {os.path.basename(dato[1])}."
        except Exception as e:
            return f"Encontré {n} pero no pude abrirlo: {e}"

    # 5) ultimo intento: solo si es un ejecutable que existe en el PATH
    import shutil
    suelto = n.split()[0] if n.split() else n
    ruta = shutil.which(n) or shutil.which(suelto)
    if ruta:
        try:
            subprocess.Popen([ruta])
            return f"Abriendo {n}."
        except Exception:
            pass
    return (f"No encontré ningún programa llamado '{n}'. Puede que no esté "
            f"instalado o que se llame distinto. Pídame 'lista de programas' "
            f"para ver lo que puedo abrir.")


def listar_programas(filtro: str = "") -> str:
    """Lista los programas y juegos que Jarvis puede abrir (opcionalmente
    filtrando por una palabra)."""
    _refrescar()
    nombres = sorted({x[0] for x in _cache["lnk"]} |
                     {g[0] for g in _cache["steam"]}, key=str.lower)
    f = _normalizar(filtro)
    if f:
        nombres = [x for x in nombres if f in _normalizar(x)]
    if not nombres:
        return "No encontré programas con ese nombre."
    extra = f" (y {len(nombres) - 40} más)" if len(nombres) > 40 else ""
    return "Puedo abrir: " + ", ".join(nombres[:40]) + extra
