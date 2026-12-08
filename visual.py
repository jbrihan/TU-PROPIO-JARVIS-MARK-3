"""
BUSQUEDA DE MATERIAL VISUAL para el visor de JARVIS.

Encuentra imagenes y videos para ilustrar lo que MARK 2 esta diciendo.
Solo busca y devuelve URLs: quien los muestra es la interfaz.
"""
import re
import urllib.parse

import requests

CAB = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
       "Accept-Language": "es-ES,es;q=0.9"}


def _wikipedia(consulta: str):
    """Imagen principal del articulo: ideal para personas, lugares y cosas."""
    try:
        r = requests.get("https://es.wikipedia.org/w/api.php",
                         params={"action": "opensearch", "search": consulta,
                                 "limit": 1, "format": "json"},
                         headers=CAB, timeout=8)
        titulos = r.json()[1]
        if not titulos:
            return None
        d = requests.get("https://es.wikipedia.org/api/rest_v1/page/summary/"
                         + urllib.parse.quote(titulos[0]),
                         headers=CAB, timeout=8).json()
        img = (d.get("originalimage") or d.get("thumbnail") or {}).get("source")
        if img:
            return {"url": img, "titulo": d.get("title", titulos[0]),
                    "fuente": "Wikipedia"}
    except Exception:
        pass
    return None


def _openverse(consulta: str):
    """Banco de imagenes libres: sirve para temas generales."""
    try:
        r = requests.get("https://api.openverse.org/v1/images/",
                         params={"q": consulta, "page_size": 3},
                         headers=CAB, timeout=10)
        for it in r.json().get("results", []):
            url = it.get("url")
            if url:
                return {"url": url, "titulo": it.get("title") or consulta,
                        "fuente": it.get("source") or "Openverse"}
    except Exception:
        pass
    return None


def buscar_imagen(consulta: str):
    """Devuelve {url, titulo, fuente} o None."""
    c = (consulta or "").strip()
    if not c:
        return None
    return _wikipedia(c) or _openverse(c)


# Solo formatos que el navegador dibuja bien. Commons tambien guarda PDF,
# TIFF, mapas SVG y audio, que no sirven para ilustrar.
_EXT_OK = (".jpg", ".jpeg", ".png", ".webp")


def _commons_varias(consulta: str, limite: int = 8) -> list:
    """Busca en el catalogo COMPLETO de Wikimedia Commons (no solo el articulo).

    Es la diferencia entre una imagen por tema y una decena.
    """
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "generator": "search", "gsrsearch": consulta,
            "gsrnamespace": 6, "gsrlimit": limite, "prop": "imageinfo",
            "iiprop": "url", "iiurlwidth": 1000, "format": "json",
        }, headers={"User-Agent": "MARK2/1.0 (asistente personal)"}, timeout=12)
        paginas = (r.json().get("query") or {}).get("pages", {})
        # 'index' conserva el orden de relevancia que devolvio el buscador
        ordenadas = sorted(paginas.values(), key=lambda p: p.get("index", 99))
        salida = []
        for p in ordenadas:
            titulo = p.get("title", "")
            if not titulo.lower().endswith(_EXT_OK):
                continue
            info = (p.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if url:
                salida.append({
                    "url": url,
                    "titulo": titulo[5:].rsplit(".", 1)[0].replace("_", " ")[:60],
                    "fuente": "Wikimedia Commons",
                })
        return salida
    except Exception:
        return []


def _openverse_varias(consulta: str, limite: int = 6) -> list:
    try:
        r = requests.get("https://api.openverse.org/v1/images/",
                         params={"q": consulta, "page_size": limite},
                         headers=CAB, timeout=12)
        return [{"url": it["url"],
                 "titulo": (it.get("title") or consulta)[:60],
                 "fuente": it.get("source") or "Openverse"}
                for it in r.json().get("results", []) if it.get("url")]
    except Exception:
        return []


def buscar_varias(consultas, total: int = 6) -> list:
    """Reune imagenes de VARIOS terminos y fuentes, sin repetir.

    Se piden todos los terminos en paralelo y se intercalan los resultados,
    para que la tanda tenga variedad y no salgan seis fotos casi iguales.
    """
    if isinstance(consultas, str):
        consultas = [consultas]
    consultas = [c.strip() for c in consultas if c and c.strip()][:6]
    if not consultas:
        return []

    import concurrent.futures as cf
    commons, openv = {}, {}
    with cf.ThreadPoolExecutor(max_workers=len(consultas) * 2) as ex:
        t_c = {c: ex.submit(_commons_varias, c, 6) for c in consultas}
        t_o = {c: ex.submit(_openverse_varias, c, 4) for c in consultas}
        for c in consultas:
            try:
                commons[c] = _relevantes(c, t_c[c].result(timeout=15))
            except Exception:
                commons[c] = []
            try:
                openv[c] = _relevantes(c, t_o[c].result(timeout=15))
            except Exception:
                openv[c] = []

    def recoger(fuente, vistas, salida):
        """Intercala: una de cada termino por ronda, para que haya variedad."""
        for ronda in range(8):
            for c in consultas:
                lista = fuente.get(c, [])
                if ronda < len(lista):
                    im = lista[ronda]
                    if im["url"] not in vistas:
                        vistas.add(im["url"])
                        salida.append(im)
                        if len(salida) >= total:
                            return True
        return False

    # Commons PRIMERO: sus resultados son mucho mas fieles al tema.
    # Openverse solo rellena, porque devuelve fotos apenas relacionadas.
    vistas, salida = set(), []
    if not recoger(commons, vistas, salida):
        recoger(openv, vistas, salida)
    return salida


_IRRELEVANTES = ("logo", "icon", "map of", "mapa de", "flag", "bandera",
                 "coat of arms", "escudo", "diagram", "chart", "graph",
                 "seal of", "location", "locator", "svg")


def _relevantes(consulta: str, imagenes: list) -> list:
    """Ordena poniendo delante las que de verdad hablan del tema.

    Sin esto se colaban logos, banderas y mapas de ubicacion, que quedan
    fuera de lugar cuando lo que se pide es 'como quedo el lugar'.
    """
    import unicodedata

    def limpio(t):
        t = unicodedata.normalize("NFD", (t or "").lower())
        return "".join(c for c in t if unicodedata.category(c) != "Mn")

    palabras = [p for p in limpio(consulta).split() if len(p) > 3]

    def puntaje(im):
        t = limpio(im.get("titulo", ""))
        p = sum(6 for w in palabras if w in t)          # coincide con lo pedido
        p -= sum(14 for m in _IRRELEVANTES if m in t)   # logos, banderas, mapas
        return -p

    return sorted(imagenes, key=puntaje)


def buscar_video(consulta: str):
    """Devuelve {id, titulo} del primer video de YouTube que coincida."""
    c = (consulta or "").strip()
    if not c:
        return None
    try:
        r = requests.get("https://www.youtube.com/results?search_query="
                         + urllib.parse.quote_plus(c), headers=CAB, timeout=10)
        m = re.search(r'"videoId":"([\w-]{11})"', r.text)
        if not m:
            return None
        vid = m.group(1)
        t = re.search(r'"videoId":"' + vid + r'".{0,900}?"title":\{"runs":'
                      r'\[\{"text":"(.*?)"', r.text, re.S)
        return {"id": vid, "titulo": t.group(1) if t else c}
    except Exception:
        return None
