"""
CONTROL DE ARCHIVOS de MARK 3.

Busca y abre archivos y carpetas del usuario por voz.

Solo lee y abre: nunca borra, mueve ni modifica nada. Un asistente por voz
puede malinterpretar una palabra, y ese error no debe poder destruir datos.

La busqueda es TOLERANTE a como el dictado escribe los nombres: ignora las
palabras de relleno ("abre la carpeta de..."), unifica sonidos que el
reconocimiento confunde ('jhon' y 'jon', la 'h' es muda) y admite
parecidos por si sobra o falta una letra.
"""
import difflib
import os
import re
import subprocess
import unicodedata


# Carpetas donde se busca (las tipicas del usuario, no todo el disco: seria
# lentisimo y llenaria los resultados de archivos de sistema).
def _carpetas_base() -> list:
    inicio = os.path.expanduser("~")
    nombres = ["Desktop", "Escritorio", "Documents", "Documentos",
               "Downloads", "Descargas", "Pictures", "Imagenes", "Imágenes",
               "Videos", "Music", "Musica", "Música"]
    rutas = []
    for base in (inicio, os.path.join(inicio, "OneDrive")):
        if not os.path.isdir(base):
            continue
        for n in nombres:
            p = os.path.join(base, n)
            if os.path.isdir(p) and p not in rutas:
                rutas.append(p)
    return rutas


PROFUNDIDAD_MAX = 4       # subcarpetas hacia adentro
MAX_RESULTADOS = 8
IGNORAR = {"node_modules", "__pycache__", ".git", "venv", ".venv",
           "AppData", "cache_voz", "site-packages"}

# Palabras que el usuario dice pero que NO forman parte del nombre. Se quitan
# antes de comparar; si no, "abre la carpeta de proyectos" no encontraba la
# carpeta "PROYECTOS" porque exigia que "carpeta" y "de" tambien estuvieran.
_RUIDO = {
    "abre", "abrir", "abreme", "abrime", "ábreme", "muestra", "muestrame",
    "muéstrame", "busca", "buscame", "búscame", "encuentra", "quiero",
    "necesito", "ver", "porfa", "porfavor",
    "archivo", "archivos", "fichero", "documento", "carpeta", "carpetas",
    "directorio", "folder",
    "el", "la", "los", "las", "un", "una", "unos", "unas", "lo",
    "de", "del", "al", "mi", "mis", "tu", "su", "sus", "ese", "esa", "este",
    "esta", "que", "se", "llama", "llamado", "llamada", "titulado", "titulada",
    "nombrado", "nombrada", "dice", "hay", "esta", "está",
    "en", "dentro", "por", "favor",
    "escritorio", "desktop",
}

_SEP = re.compile(r"[\s._\-()\[\]]+")


def _normalizar(t: str) -> str:
    """Minusculas y sin tildes, para comparar sin importar como se escriba."""
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _fonetico(t: str) -> str:
    """Esqueleto sonoro en espanol: los sonidos que el dictado confunde se
    unifican. Asi 'jon'/'jhon' (h muda) o 'espectre'/'specter' dejan de ser
    palabras distintas para la busqueda."""
    t = _normalizar(t)
    t = t.replace("h", "")                       # la h no suena
    t = t.replace("v", "b").replace("w", "b")
    t = t.replace("ll", "y").replace("y", "i")
    t = t.replace("z", "s")
    t = re.sub(r"c(?=[ei])", "s", t)
    t = re.sub(r"qu?|k", "c", t)                 # que/qu/q/k -> mismo sonido "c"
    t = t.replace("x", "s")
    t = re.sub(r"(.)\1+", r"\1", t)              # colapsa letras repetidas
    return t


def _tokens(consulta: str) -> list:
    """Palabras significativas de lo que pidio el usuario (sin relleno)."""
    brutos = [_normalizar(p) for p in _SEP.split(consulta or "") if p]
    limpios = [p for p in brutos if p and p not in _RUIDO]
    return limpios or brutos     # si todo era relleno, usa lo que haya


def _coincide(tok: str, palabras: list, palabras_fon: list) -> float:
    """Cuanto encaja un token con alguna palabra del nombre (0 = nada, 1 = exacto)."""
    tf = _fonetico(tok)
    mejor = 0.0
    for w, wf in zip(palabras, palabras_fon):
        if tok == w:
            return 1.0
        if len(tok) >= 3 and tok in w:
            mejor = max(mejor, 0.9)
        if tf and (tf == wf or (len(tf) >= 3 and tf in wf)):
            mejor = max(mejor, 0.82)
        r = difflib.SequenceMatcher(None, tok, w).ratio()
        if r >= 0.80:
            mejor = max(mejor, r)
        rf = difflib.SequenceMatcher(None, tf, wf).ratio()
        if rf >= 0.82:
            mejor = max(mejor, rf - 0.05)
    return mejor


def _puntaje(nombre: str, tokens: list) -> int:
    """Que tan bien coincide un archivo/carpeta con lo buscado (0 = no coincide)."""
    n = _normalizar(nombre)
    palabras = [p for p in _SEP.split(n) if p] or [n]
    palabras_fon = [_fonetico(p) for p in palabras]

    aciertos = 0
    suma = 0.0
    for tok in tokens:
        c = _coincide(tok, palabras, palabras_fon)
        if c > 0:
            aciertos += 1
            suma += c

    if aciertos == 0:
        return 0
    # Tiene que encajar al menos la mitad (redondeando hacia arriba) de las
    # palabras que se pidieron; con una sola palabra, esa palabra.
    if aciertos < (len(tokens) + 1) // 2:
        return 0

    p = int(suma * 12) + 8 * aciertos
    if palabras[0].startswith(tokens[0]):
        p += 6
    if aciertos == len(tokens):
        p += 25                        # coinciden TODAS: casi seguro es este
    p += max(0, 16 - len(n) // 4)      # los nombres cortos suelen ser el buscado
    return p


def _buscar(tokens: list, tipo: str) -> list:
    """Recorre las carpetas del usuario. `tipo`: 'archivo', 'carpeta' o 'ambos'.

    Devuelve [(puntaje, ruta, es_carpeta), ...] ordenado de mejor a peor.
    """
    encontrados = []
    for base in _carpetas_base():
        base_nivel = base.rstrip(os.sep).count(os.sep)
        for raiz, dirs, ficheros in os.walk(base):
            dirs[:] = [d for d in dirs
                       if d not in IGNORAR and not d.startswith(".")]
            if raiz.count(os.sep) - base_nivel >= PROFUNDIDAD_MAX:
                dirs[:] = []
            candidatos = []
            if tipo in ("carpeta", "ambos"):
                candidatos += [(d, True) for d in dirs]
            if tipo in ("archivo", "ambos"):
                candidatos += [(f, False) for f in ficheros]
            for nombre, es_dir in candidatos:
                pts = _puntaje(nombre, tokens)
                if pts:
                    encontrados.append((pts, os.path.join(raiz, nombre), es_dir))
    encontrados.sort(key=lambda x: -x[0])
    return encontrados


def _abrir_ruta(ruta: str, es_dir: bool):
    if es_dir:
        subprocess.Popen(["explorer", ruta])
    else:
        os.startfile(ruta)


def buscar_archivo(nombre: str) -> str:
    """Lista los archivos y carpetas que coinciden con lo buscado."""
    tokens = _tokens(nombre)
    if not tokens:
        return "Digame que archivo busco."
    res = _buscar(tokens, "ambos")
    if not res:
        return (f"No encontre nada parecido a '{nombre}' en sus carpetas "
                f"habituales.")
    lineas = [f"- {os.path.basename(r)}  ({'carpeta' if d else 'archivo'}, "
              f"en {os.path.dirname(r)})"
              for _, r, d in res[:MAX_RESULTADOS]]
    total = (f" (mostrando {MAX_RESULTADOS} de {len(res)})"
             if len(res) > MAX_RESULTADOS else "")
    return f"Encontre {len(res)}{total}:\n" + "\n".join(lineas)


def abrir_archivo(nombre: str) -> str:
    """Abre el archivo que mejor coincide; si no hay, prueba con carpetas."""
    tokens = _tokens(nombre)
    if not tokens:
        return "Digame que archivo abrir."
    res = _buscar(tokens, "archivo") or _buscar(tokens, "carpeta")
    if not res:
        return f"No encontre ningun archivo ni carpeta parecido a '{nombre}'."
    _, ruta, es_dir = res[0]
    try:
        _abrir_ruta(ruta, es_dir)
    except Exception as e:
        return f"Encontre {os.path.basename(ruta)} pero no pude abrirlo: {e}"
    otros = (f" Habia {len(res) - 1} mas con nombre parecido."
             if len(res) > 1 else "")
    return f"Abriendo {os.path.basename(ruta)}.{otros}"


def abrir_carpeta(nombre: str) -> str:
    """Abre una carpeta en el Explorador de Windows."""
    n = (nombre or "").strip()
    if not n:
        return "Digame que carpeta abrir."

    # Atajos a las carpetas del sistema
    inicio = os.path.expanduser("~")
    atajos = {
        "escritorio": ["Desktop", "Escritorio"],
        "descargas": ["Downloads", "Descargas"],
        "documentos": ["Documents", "Documentos"],
        "imagenes": ["Pictures", "Imagenes", "Imágenes"],
        "fotos": ["Pictures", "Imagenes", "Imágenes"],
        "videos": ["Videos"],
        "musica": ["Music", "Musica", "Música"],
    }
    clave = _normalizar(n)
    if clave in atajos:
        for base in (inicio, os.path.join(inicio, "OneDrive")):
            for c in atajos[clave]:
                p = os.path.join(base, c)
                if os.path.isdir(p):
                    subprocess.Popen(["explorer", p])
                    return f"Abriendo la carpeta {n}."

    tokens = _tokens(n)
    if not tokens:
        return "Digame que carpeta abrir."
    res = _buscar(tokens, "carpeta") or _buscar(tokens, "archivo")
    if not res:
        return f"No encontre ninguna carpeta parecida a '{n}'."
    _, ruta, es_dir = res[0]
    try:
        _abrir_ruta(ruta, es_dir)
    except Exception as e:
        return f"Encontre {os.path.basename(ruta)} pero no pude abrirlo: {e}"
    otros = (f" Habia {len(res) - 1} mas con nombre parecido."
             if len(res) > 1 else "")
    return f"Abriendo {os.path.basename(ruta)}.{otros}"
