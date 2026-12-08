"""
Los PODERES de Jarvis (las acciones que puede ejecutar).

Cada funcion es una capacidad. El cerebro (brain.py) decide cual usar.
Agregar un poder nuevo = agregar una funcion aca + describirla en TOOLS.
"""
import os
import re
import subprocess
import time
import urllib.parse
import webbrowser
import datetime
import requests

import agenda
import archivos
import memoria
import programas
import teclado
import ventanas
import visual
from config import CIUDAD, PAIS

# ---- Visor: como las herramientas le muestran cosas a la pantalla ----
# La interfaz registra aqui su funcion; las herramientas solo la llaman.
_visor = None


def registrar_visor(callback):
    global _visor
    _visor = callback


# ---- Pantalla propia: la interfaz registra aqui como minimizarse/ocultarse ----
_pantalla_propia = None


def registrar_pantalla_propia(callback):
    global _pantalla_propia
    _pantalla_propia = callback


# Marca si en el turno actual ya se ilustro algo. La interfaz la usa para
# poner una imagen por su cuenta cuando el cerebro se olvido de pedirla.
_ilustrado = False


def reiniciar_ilustrado():
    global _ilustrado
    _ilustrado = False


def ya_ilustro() -> bool:
    return _ilustrado


def _mostrar(tipo: str, datos: dict):
    global _ilustrado
    _ilustrado = True
    if _visor:
        try:
            _visor(tipo, datos)
        except Exception:
            pass


# ----------------- IMPLEMENTACION DE CADA PODER -----------------

# abrir_programa / listar_programas viven en programas.py (lanzador real: Menu
# Inicio, juegos de Steam, registro de Windows). Se re-exponen aca para el
# catalogo TOOLS.
abrir_programa = programas.abrir_programa
listar_programas = programas.listar_programas


def buscar_en_internet(consulta: str) -> str:
    """Abre una busqueda de Google en el navegador."""
    webbrowser.open(f"https://www.google.com/search?q={consulta}")
    return f"Buscando '{consulta}' en internet."


def obtener_hora() -> str:
    """Devuelve la fecha y hora actual."""
    ahora = datetime.datetime.now()
    return ahora.strftime("Son las %H:%M del %d de %B de %Y.")


CIUDAD_POR_DEFECTO = f"{CIUDAD},{PAIS}"

# El servicio de clima tarda varios segundos y el dato no cambia minuto a
# minuto, asi que se guarda un rato. Evita que el usuario espere de mas.
_CACHE_CLIMA = {}
CLIMA_VIGENCIA = 600      # segundos


def obtener_clima(ciudad: str = "") -> str:
    """Consulta el clima actual de una ciudad (API gratuita, sin clave).

    Si no se indica ciudad usa la del usuario.
    """
    lugar = (ciudad or "").strip() or CIUDAD_POR_DEFECTO
    # "Lima", "lima,peru" y vacio deben compartir la misma entrada,
    # si no el cache falla justo en el caso mas frecuente.
    clave = lugar.split(",")[0].strip().lower()

    guardado = _CACHE_CLIMA.get(clave)
    if guardado and time.time() - guardado[0] < CLIMA_VIGENCIA:
        return guardado[1]

    try:
        r = requests.get(
            f"https://wttr.in/{lugar}?format=%C,+%t,+sensacion+%f,+humedad+%h"
            "&lang=es",
            timeout=10)
        texto = f"Clima en {lugar.split(',')[0]}: {r.text.strip()}"
        _CACHE_CLIMA[clave] = (time.time(), texto)
        return texto
    except Exception as e:
        if guardado:                      # sirve el dato viejo antes que fallar
            return guardado[1]
        return f"No pude consultar el clima: {e}"


# Rutas de instalacion habituales de Chrome / Edge en Windows. Se usan para
# abrir la musica en su PROPIA ventana (modo app: sin pestanas ni barra de
# direcciones) cuando el navegador no esta en el PATH.
_NAVEGADORES_VENTANA = (
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
)


def _abrir_en_ventana_aparte(url: str) -> bool:
    """Abre la URL en una VENTANA dedicada del navegador (no una pestana mas).

    Devuelve True si consiguio lanzar el navegador en modo ventana.
    """
    import shutil

    # 1) chrome / msedge / brave si estan en el PATH
    for exe in ("chrome", "msedge", "brave"):
        ruta = shutil.which(exe)
        if ruta:
            try:
                subprocess.Popen([ruta, "--new-window", f"--app={url}"])
                return True
            except Exception:
                pass

    # 2) rutas de instalacion tipicas de Windows
    for patron in _NAVEGADORES_VENTANA:
        ruta = os.path.expandvars(patron)
        if os.path.exists(ruta):
            try:
                subprocess.Popen([ruta, "--new-window", f"--app={url}"])
                return True
            except Exception:
                pass
    return False


def _buscar_video_youtube(consulta: str):
    """Primer resultado de YouTube para la consulta. Devuelve (id, titulo) o (None, None)."""
    r = requests.get(
        "https://www.youtube.com/results?search_query="
        + urllib.parse.quote_plus(consulta),
        headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "es"},
        timeout=10)
    m = re.search(r'"videoId":"([\w-]{11})"', r.text)
    if not m:
        return None, None
    vid = m.group(1)
    t = re.search(r'"videoId":"' + vid + r'".{0,900}?"title":\{"runs":'
                  r'\[\{"text":"(.*?)"', r.text, re.S)
    return vid, (t.group(1) if t else consulta)


def poner_musica(busqueda: str) -> str:
    """Pone musica de YouTube en una VENTANA APARTE y la deja sonando.

    Abre una ventana propia del navegador (no una pestana mas) directamente en
    el primer video que coincide, ya reproduciendose. Si no encuentra Chrome ni
    Edge para la ventana dedicada, cae en el navegador por defecto.
    """
    q = (busqueda or "").strip()
    if not q:
        return "Digame que musica quiere escuchar."

    try:
        vid, titulo = _buscar_video_youtube(q)
    except Exception:
        vid, titulo = None, None

    if vid:
        url = f"https://www.youtube.com/watch?v={vid}"
        detalle = titulo or q
    else:
        # No se pudo resolver el video: al menos abrimos la busqueda.
        url = ("https://www.youtube.com/results?search_query="
               + urllib.parse.quote_plus(q))
        detalle = q

    if _abrir_en_ventana_aparte(url):
        destino = "en una ventana aparte"
    else:
        webbrowser.open(url)
        destino = "en el navegador"

    if not vid:
        return f"Abri la busqueda de {q} en YouTube {destino}."
    return f"Reproduciendo {detalle} {destino}."


SITIOS = {
    "youtube": "https://www.youtube.com",
    "facebook": "https://www.facebook.com",
    "tiktok": "https://www.tiktok.com",
    "instagram": "https://www.instagram.com",
    "gmail": "https://mail.google.com",
    "correo": "https://mail.google.com",
    "google": "https://www.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "netflix": "https://www.netflix.com",
    "spotify": "https://open.spotify.com",
    "wikipedia": "https://es.wikipedia.org",
    "drive": "https://drive.google.com",
    "canva": "https://www.canva.com",
    "capcut": "https://www.capcut.com",
    "hotmart": "https://www.hotmart.com",
}


def abrir_pagina(sitio: str) -> str:
    """Abre una pagina web en el navegador (nombre conocido, dominio o URL)."""
    s = (sitio or "").strip().lower()
    if not s:
        return "Digame que pagina abrir."
    url = SITIOS.get(s.replace(" ", ""))
    if not url:
        if s.startswith("http"):
            url = s
        elif "." in s:
            url = "https://" + s
        else:
            url = "https://" + s.replace(" ", "") + ".com"
    webbrowser.open(url)
    return f"Abriendo {s}."


NAVEGADOR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
             "Accept-Language": "es-ES,es;q=0.9"}

# Wikipedia y las respuestas rapidas buscan por TITULO: con una pregunta
# completa ("quien es Nikola Tesla") no encuentran nada, con el termino solo
# ("Nikola Tesla") si. Esto recorta la pregunta y deja el tema.
_ARRANQUES = (
    "quien es", "quién es", "quien fue", "quién fue", "quienes son",
    "que es", "qué es", "que fue", "qué fue", "que son", "qué son",
    "cuentame sobre", "cuéntame sobre", "cuentame de", "cuéntame de",
    "hablame de", "háblame de", "informacion sobre", "información sobre",
    "buscame", "búscame", "busca sobre", "busca", "dime quien es",
    "dime que es", "dime sobre", "explicame", "explícame",
)
_COLAS = (" por favor", " porfavor", " para mi", " para mí")


def _tema(consulta: str) -> str:
    """Deja solo el tema de una pregunta hablada."""
    t = " ".join(consulta.strip().strip("¿?¡!.,").split())
    bajo = t.lower()
    for a in sorted(_ARRANQUES, key=len, reverse=True):
        if bajo.startswith(a + " "):
            t = t[len(a):].strip()
            bajo = t.lower()
            break
    for c in _COLAS:
        if bajo.endswith(c):
            t = t[: -len(c)].strip()
            break
    for art in ("el ", "la ", "los ", "las ", "un ", "una "):
        if t.lower().startswith(art):
            t = t[len(art):]
            break
    return t.strip("¿?¡!.,") or consulta


def _fuente_wikipedia(c: str):
    """Resumen enciclopedico (personas, conceptos, historia)."""
    try:
        r = requests.get("https://es.wikipedia.org/w/api.php",
                         params={"action": "opensearch", "search": c,
                                 "limit": 1, "format": "json"},
                         headers=NAVEGADOR, timeout=8)
        titulos = r.json()[1]
        if not titulos:
            return None
        r2 = requests.get("https://es.wikipedia.org/api/rest_v1/page/summary/"
                          + urllib.parse.quote(titulos[0]),
                          headers=NAVEGADOR, timeout=8)
        extracto = (r2.json().get("extract") or "").strip()
        return f"[Wikipedia — {titulos[0]}] {extracto[:900]}" if extracto else None
    except Exception:
        return None


def _fuente_respuesta_rapida(c: str):
    """Respuesta directa de DuckDuckGo (definiciones, datos puntuales)."""
    try:
        j = requests.get("https://api.duckduckgo.com/",
                         params={"q": c, "format": "json", "no_html": 1,
                                 "skip_disambig": 1},
                         headers=NAVEGADOR, timeout=8).json()
        texto = (j.get("AbstractText") or j.get("Answer") or "").strip()
        if texto:
            fuente = j.get("AbstractSource") or "DuckDuckGo"
            return f"[{fuente}] {texto[:600]}"
        temas = j.get("RelatedTopics") or []
        for t in temas[:1]:
            if isinstance(t, dict) and t.get("Text"):
                return f"[DuckDuckGo] {t['Text'][:400]}"
    except Exception:
        pass
    return None


def _fuente_web(c: str):
    """Fragmentos de resultados web: sirve para informacion ACTUAL."""
    try:
        r = requests.post("https://html.duckduckgo.com/html/",
                          data={"q": c}, headers=NAVEGADOR, timeout=12)
        crudos = re.findall(r'result__snippet[^>]*>(.*?)</a>', r.text, re.S)
        limpios = []
        for f in crudos:
            t = re.sub(r"<[^>]+>", "", f)
            t = (t.replace("&quot;", '"').replace("&#x27;", "'")
                  .replace("&amp;", "&").replace("&nbsp;", " ")
                  .replace("&lt;", "<").replace("&gt;", ">"))
            t = " ".join(t.split())
            if len(t) > 40:
                limpios.append(t[:320])
            if len(limpios) == 4:
                break
        if limpios:
            return "[Resultados web actuales]\n" + "\n".join(
                f"- {t}" for t in limpios)
    except Exception:
        pass
    return None


def buscar_informacion(consulta: str) -> str:
    """Busca en varias fuentes y devuelve material para que MARK 3 lo explique.

    Combina Wikipedia (enciclopedico), la respuesta rapida de DuckDuckGo y
    fragmentos de resultados web (para datos de hoy: precios, noticias,
    resultados). Asi responde tanto '¿quien fue Tesla?' como '¿a cuanto esta
    el dolar?'.
    """
    c = (consulta or "").strip()
    if not c:
        return "Digame que informacion buscar."

    # Wikipedia y la respuesta rapida necesitan el tema pelado; la busqueda
    # web funciona mejor con la pregunta tal cual la dijo el usuario.
    tema = _tema(c)

    # Las tres fuentes en paralelo: tarda lo que la mas lenta, no la suma.
    import concurrent.futures as cf
    partes = []
    with cf.ThreadPoolExecutor(max_workers=3) as ex:
        futuros = [ex.submit(_fuente_respuesta_rapida, tema),
                   ex.submit(_fuente_wikipedia, tema),
                   ex.submit(_fuente_web, c)]
        for fu in futuros:
            try:
                r = fu.result(timeout=14)
            except Exception:
                r = None
            if r:
                partes.append(r)

    if not partes:
        return (f"No encontre informacion sobre '{c}'. Puede intentar con "
                f"otras palabras.")
    return "\n\n".join(partes)


def _en_segundo_plano(buscar, consulta, tipo):
    """Busca el material y lo muestra SIN hacer esperar a la respuesta.

    Si se buscara aqui mismo, MARK 3 se quedaria callado 1 o 2 segundos
    mientras la imagen viaja por internet. Asi habla ya, y lo visual aparece
    cuando esta listo.
    """
    import threading

    def tarea():
        r = buscar(consulta)
        if r:
            _mostrar(tipo, r)
    threading.Thread(target=tarea, daemon=True).start()


def mostrar_imagen(consulta: str) -> str:
    """Busca una imagen y la muestra en la pantalla de MARK 3."""
    _en_segundo_plano(visual.buscar_imagen, consulta, "imagen")
    return f"Listo, mostrando '{consulta}' en pantalla. Sigue hablando."


def mostrar_video(busqueda: str) -> str:
    """Busca un video y lo reproduce DENTRO de la pantalla de MARK 3."""
    _en_segundo_plano(visual.buscar_video, busqueda, "video")
    return f"Listo, reproduciendo '{busqueda}' en pantalla. Sigue hablando."


def mostrar_galeria(consultas, titulo: str = "") -> str:
    """Muestra varias imagenes del tema, apareciendo de a una."""
    if isinstance(consultas, str):
        consultas = [c.strip() for c in consultas.split(",") if c.strip()]
    consultas = list(consultas or [])[:6]
    if not consultas:
        return "Digame que imagenes mostrar."

    def tarea():
        items = visual.buscar_varias(consultas, total=6)
        if items:
            _mostrar("galeria", {"titulo": titulo or "", "items": items})

    import threading
    threading.Thread(target=tarea, daemon=True).start()
    return ("Listo, las imagenes van apareciendo en pantalla mientras hablas. "
            "Sigue con tu explicacion.")


def mostrar_tarjetas(titulo: str, tarjetas) -> str:
    """Muestra una cuadricula de tarjetas (ideal para listas y ejemplos).

    Acepta el formato simple de texto ("Titulo | texto" por linea) y tambien
    una lista de diccionarios, por si el modelo la manda asi.
    """
    limpias = []

    if isinstance(tarjetas, str):
        for linea in tarjetas.splitlines():
            linea = linea.strip().lstrip("-*• ").strip()
            if not linea:
                continue
            cab, _, cuerpo = linea.partition("|")
            limpias.append({"titulo": cab.strip(), "texto": cuerpo.strip()})
    else:
        for t in (tarjetas or []):
            if isinstance(t, dict):
                limpias.append({"titulo": str(t.get("titulo", "")),
                                "texto": str(t.get("texto", ""))})
            else:
                cab, _, cuerpo = str(t).partition("|")
                limpias.append({"titulo": cab.strip(), "texto": cuerpo.strip()})

    limpias = [t for t in limpias if t["titulo"] or t["texto"]][:8]
    if not limpias:
        return "No habia tarjetas que mostrar."
    _mostrar("tarjetas", {"titulo": titulo or "", "items": limpias})
    return f"Listo, {len(limpias)} tarjetas en pantalla. Sigue hablando."


def mostrar_mapa(lugar: str) -> str:
    """Muestra un mapa de relieve 3D del lugar, con marcadores flotantes."""
    l = (lugar or "").strip()
    if not l:
        return "Digame que lugar mostrar."

    def tarea():
        import concurrent.futures as cf
        import mapa as m

        # El mapa y las fotos se buscan a la vez
        with cf.ThreadPoolExecutor(max_workers=2) as ex:
            f_mapa = ex.submit(m.preparar_mapa, l)
            f_fotos = ex.submit(visual.buscar_varias,
                                [l, f"{l} paisaje", f"{l} landscape"], 4)
            d = f_mapa.result()
            imagenes = f_fotos.result()
        if not d:
            return
        d["fotos"] = [{"url": i["url"], "titulo": i["titulo"][:34]}
                      for i in imagenes]

        # Lugares cercanos, ubicados dentro del bloque del mapa
        cerca = m.marcadores_cerca(d["lat"], d["lon"], 4)
        fx, fy = m._tile_xy(d["lat"], d["lon"], m.ZOOM)
        x0, y0 = int(fx) - m.LADO // 2, int(fy) - m.LADO // 2
        marcas = []
        for c in cerca:
            if c["nombre"].upper() == d["nombre"]:
                continue
            tx, ty = m._tile_xy(c["lat"], c["lon"], m.ZOOM)
            u, v = (tx - x0) / m.LADO, (ty - y0) / m.LADO
            if 0.04 < u < 0.96 and 0.04 < v < 0.96:
                marcas.append({"nombre": c["nombre"], "u": u, "v": v})
        d["marcadores"] = marcas[:4]
        _mostrar("mapa", d)

    import threading
    threading.Thread(target=tarea, daemon=True).start()
    return (f"Listo, el mapa de relieve de {l} se esta armando en pantalla. "
            f"Sigue con tu explicacion.")


def mostrar_clima(ciudad: str = "") -> str:
    """Muestra el widget del clima en pantalla."""
    lugar = (ciudad or "").strip() or CIUDAD_POR_DEFECTO

    def tarea():
        try:
            # Sin User-Agent de navegador: wttr.in devuelve HTML a los
            # navegadores y texto plano al resto. Aca queremos texto.
            r = requests.get(
                f"https://wttr.in/{lugar}?format=%t|%C|%h|%w|%p|%f&lang=es",
                timeout=10)
            p = [x.strip() for x in r.text.strip().split("|")]
            while len(p) < 6:
                p.append("—")
            _mostrar("clima", {
                "ciudad": lugar.split(",")[0].upper(),
                "temp": p[0].replace("+", ""), "desc": p[1],
                "humedad": p[2], "viento": p[3], "lluvia": p[4],
                "sensacion": p[5].replace("+", ""),
            })
        except Exception:
            pass

    import threading
    threading.Thread(target=tarea, daemon=True).start()
    return f"Listo, clima de {lugar.split(',')[0]} en pantalla. Sigue hablando."


_WIDGETS = {
    "principal": ("principal", "el visor"),
    "visor": ("principal", "el visor"),
    "chat": ("chat", "la conversacion"),
    "conversacion": ("chat", "la conversacion"),
    "clima": ("clima", "el clima"),
    "tiempo": ("clima", "el clima"),
    "musica": ("musica", "la musica"),
    "reproductor": ("musica", "la musica"),
    "todos": ("todos", "todos los paneles"),
}


def _normalizar_widget(nombre: str):
    import unicodedata
    n = unicodedata.normalize("NFD", (nombre or "").lower().strip())
    n = "".join(c for c in n if unicodedata.category(c) != "Mn")
    for clave, valor in _WIDGETS.items():
        if clave in n:
            return valor
    return None


def abrir_widget(nombre: str) -> str:
    """Abre un panel en pantalla sin cerrar los demas."""
    w = _normalizar_widget(nombre)
    if not w:
        return (f"No tengo un panel llamado '{nombre}'. Tengo: visor, "
                f"conversacion, clima y musica.")
    if w[0] == "todos":
        for k in ("principal", "chat", "clima", "musica"):
            _mostrar("__abrir__", {"widget": k})
        return "Todos los paneles abiertos."
    _mostrar("__abrir__", {"widget": w[0]})
    return f"Abriendo {w[1]}."


def cerrar_widget(nombre: str) -> str:
    """Cierra un panel de la pantalla."""
    w = _normalizar_widget(nombre)
    if not w:
        return (f"No tengo un panel llamado '{nombre}'. Tengo: visor, "
                f"conversacion, clima y musica.")
    _mostrar("__cerrar__", {"widget": w[0]})
    return f"Cerrando {w[1]}."


def mostrar_datos(titulo: str, contenido: str) -> str:
    """Muestra un panel de datos con estetica HUD en la pantalla."""
    _mostrar("datos", {"titulo": titulo or "DATOS",
                       "contenido": contenido or ""})
    return "Panel mostrado en pantalla."


def clima_cacheado():
    """Devuelve el clima local si ya se consulto hace poco, si no None.

    Lo usa el cerebro para incluirlo en su contexto sin esperar a la red.
    """
    guardado = _CACHE_CLIMA.get(CIUDAD_POR_DEFECTO.split(",")[0].lower())
    if guardado and time.time() - guardado[0] < CLIMA_VIGENCIA:
        return guardado[1]
    return None


def control_multimedia(accion: str) -> str:
    """Controla la reproduccion: 'play', 'pausa', 'siguiente', 'anterior',
    'subir volumen', 'bajar volumen'. Funciona con Spotify, YouTube, etc."""
    try:
        import ctypes
        teclas = {
            "play": 0xB3, "pausa": 0xB3, "pause": 0xB3,
            "siguiente": 0xB0, "anterior": 0xB1,
            "subir volumen": 0xAF, "bajar volumen": 0xAE,
            "silenciar": 0xAD,
        }
        vk = teclas.get(accion.lower())
        if vk is None:
            return f"No conozco la accion '{accion}'."
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        return f"Hecho: {accion}."
    except Exception as e:
        return f"No pude controlar multimedia: {e}"


def mirar_pantalla() -> list:
    """Captura la pantalla y la devuelve como imagen para que el cerebro la vea."""
    import vista
    try:
        media, datos = vista.capturar_pantalla()
    except Exception as e:
        return (f"No pude capturar la pantalla: {e}. "
                f"Puede que falte instalar Pillow (pip install pillow).")
    return [
        {"type": "image", "source": {"type": "base64",
                                     "media_type": media, "data": datos}},
        {"type": "text", "text": "Esto es lo que hay ahora mismo en la "
                                 "pantalla del senor. Responde su pregunta "
                                 "sobre lo que se ve, o describelo si no "
                                 "pregunto nada concreto. Sé breve y al grano."},
    ]


def mirar_camara(indice: int = 0) -> list:
    """Toma un fotograma de la webcam y lo devuelve como imagen para el cerebro."""
    import vista
    try:
        res = vista.capturar_camara(int(indice or 0))
    except Exception as e:
        return f"No pude usar la camara: {e}"
    if not res:
        return ("No pude tomar imagen de la camara. Revise que este "
                "conectada, que ninguna otra aplicacion la este usando y que "
                "opencv-python este instalado (pip install opencv-python).")
    media, datos = res
    return [
        {"type": "image", "source": {"type": "base64",
                                     "media_type": media, "data": datos}},
        {"type": "text", "text": "Esto es lo que ve la camara ahora mismo. "
                                 "Responde la pregunta del senor sobre lo que "
                                 "aparece, o describe la escena. Sé breve."},
    ]


def pantalla_jarvis(accion: str) -> str:
    """Minimiza, oculta o vuelve a mostrar la PROPIA pantalla de Jarvis."""
    import unicodedata
    a = unicodedata.normalize("NFD", (accion or "").lower())
    a = "".join(c for c in a if unicodedata.category(c) != "Mn").strip()

    mapa = {
        "minimizar": "minimizar", "minimiza": "minimizar", "minimizate": "minimizar",
        "baja": "minimizar", "modo voz": "minimizar", "solo voz": "minimizar",
        "solo habla": "minimizar", "quitate": "minimizar", "apartate": "minimizar",
        "ocultar": "ocultar", "oculta": "ocultar", "ocultate": "ocultar",
        "esconder": "ocultar", "escondete": "ocultar", "desaparece": "ocultar",
        "mostrar": "mostrar", "muestra": "mostrar", "muestrate": "mostrar",
        "vuelve": "mostrar", "restaurar": "mostrar", "aparece": "mostrar",
        "regresa": "mostrar", "volve": "mostrar",
    }
    accion_real = mapa.get(a)
    if accion_real is None:
        for k, v in mapa.items():
            if k in a:
                accion_real = v
                break
    if accion_real is None:
        return "Puedo minimizarme, ocultarme o volver a mostrarme."

    if not _pantalla_propia:
        return "Todavia no puedo controlar mi propia pantalla."
    if not _pantalla_propia(accion_real):
        return "No pude cambiar mi pantalla."
    return {
        "minimizar": "Me minimizo, senor. Sigo escuchandole; llameme cuando quiera.",
        "ocultar": "Me quito de la vista. Aqui sigo, atento a su voz.",
        "mostrar": "Aqui estoy, senor.",
    }[accion_real]


# ----------------- CATALOGO PARA EL CEREBRO -----------------
# Le dice a la IA que poderes existen y como llamarlos.
TOOLS = [
    {
        "name": "abrir_programa",
        "description": "Abre un programa, aplicacion o JUEGO por su nombre "
                       "hablado: 'steam', 'photoshop', 'fl studio', 'discord', "
                       "'capcut', 'chrome', 'calculadora'. Tambien lanza "
                       "juegos de Steam directo: 'abre el dota', 'ejecuta "
                       "Counter Strike'. Lo busca en el Menu Inicio, en los "
                       "juegos de Steam instalados y en el registro de "
                       "Windows, asi que casi cualquier cosa instalada sirve. "
                       "Para carpetas usa abrir_carpeta y para documentos "
                       "abrir_archivo.",
        "input_schema": {
            "type": "object",
            "properties": {"nombre": {"type": "string",
                                      "description": "Nombre del programa o juego"}},
            "required": ["nombre"],
        },
    },
    {
        "name": "listar_programas",
        "description": "Dice que programas y juegos puede abrir Jarvis. "
                       "Opcional 'filtro' para acotar (ej. 'adobe').",
        "input_schema": {
            "type": "object",
            "properties": {"filtro": {"type": "string",
                                      "description": "Palabra para filtrar; opcional"}},
        },
    },
    {
        "name": "buscar_en_internet",
        "description": "Abre el navegador con resultados de Google (para que "
                       "el usuario VEA la busqueda). Si lo que quiere es que "
                       "le CUENTES/leas la informacion, usa buscar_informacion.",
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string", "description": "Que buscar"}},
            "required": ["consulta"],
        },
    },
    {
        "name": "buscar_informacion",
        "description": "Busca en internet (Wikipedia + buscadores web) y "
                       "devuelve material en bruto de varias fuentes. Usalo "
                       "para CUALQUIER cosa que no sepas o que pueda haber "
                       "cambiado: quien es alguien, que es algo, precios de "
                       "hoy, noticias, cotizaciones, resultados, novedades. "
                       "Despues RESUME el resultado con tus palabras en 1-2 "
                       "frases habladas; nunca leas las fuentes tal cual ni "
                       "menciones que son fragmentos.",
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string",
                                        "description": "Que buscar, en palabras naturales"}},
            "required": ["consulta"],
        },
    },
    {
        "name": "buscar_archivo",
        "description": "Busca archivos del usuario por nombre en sus carpetas "
                       "(Escritorio, Documentos, Descargas, Imagenes, Videos, "
                       "Musica) y devuelve la lista encontrada.",
        "input_schema": {
            "type": "object",
            "properties": {"nombre": {"type": "string",
                                      "description": "Palabras del nombre del archivo"}},
            "required": ["nombre"],
        },
    },
    {
        "name": "abrir_archivo",
        "description": "Busca un archivo del usuario y lo ABRE con el "
                       "programa que corresponda (Word, PDF, imagen, video...).",
        "input_schema": {
            "type": "object",
            "properties": {"nombre": {"type": "string",
                                      "description": "Palabras del nombre del archivo"}},
            "required": ["nombre"],
        },
    },
    {
        "name": "abrir_carpeta",
        "description": "Abre una carpeta en el Explorador de Windows. Acepta "
                       "nombres del sistema (escritorio, descargas, "
                       "documentos, imagenes, videos, musica) o el nombre de "
                       "cualquier carpeta del usuario.",
        "input_schema": {
            "type": "object",
            "properties": {"nombre": {"type": "string",
                                      "description": "Nombre de la carpeta"}},
            "required": ["nombre"],
        },
    },
    {
        "name": "mostrar_video",
        "description": "Reproduce un video de YouTube DENTRO de la pantalla "
                       "de MARK 3. Usalo cuando el usuario pide ver un video "
                       "en la pantalla, o cuando un video ilustra mejor lo "
                       "que explicas. Para poner musica normal usa "
                       "poner_musica (ventana aparte), NO esto.",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string",
                                        "description": "Cancion, artista o tema del video"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "mostrar_imagen",
        "description": "Muestra una imagen en la pantalla de MARK 3 para "
                       "ILUSTRAR lo que estas diciendo. Usalo generosamente: "
                       "si hablas de una persona, un lugar, un animal, un "
                       "objeto o un concepto visual, muestra su imagen "
                       "mientras lo explicas.",
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string",
                                        "description": "Que imagen buscar"}},
            "required": ["consulta"],
        },
    },
    {
        "name": "mostrar_galeria",
        "description": "Muestra VARIAS imagenes del tema, que van apareciendo "
                       "de a una mientras hablas. Es la forma preferida de "
                       "ilustrar: usala siempre que hables de una persona, un "
                       "lugar, un hecho o un tema visual.\n"
                       "CLAVE: manda entre 3 y 5 terminos de busqueda "
                       "DISTINTOS y ESPECIFICOS que cubran angulos del tema, "
                       "no la misma palabra repetida. Incluye alguno en "
                       "ingles: el catalogo de imagenes es mucho mayor.\n"
                       "Ejemplo para un terremoto: ['terremoto Chile 2010', "
                       "'earthquake damage building', 'rescate escombros "
                       "sismo', 'edificio colapsado']. Ejemplo para una "
                       "persona: ['MrBeast youtuber', 'MrBeast 2023', "
                       "'MrBeast philanthropy'].\n"
                       "Terminos genericos de una sola palabra dan resultados "
                       "equivocados: 'terremoto' devuelve una escultura.",
        "input_schema": {
            "type": "object",
            "properties": {
                "consultas": {"type": "array", "items": {"type": "string"},
                              "description": "3 a 5 busquedas distintas y especificas"},
                "titulo": {"type": "string", "description": "Titulo del conjunto"},
            },
            "required": ["consultas"],
        },
    },
    {
        "name": "mostrar_tarjetas",
        "description": "Muestra una cuadricula de tarjetas con titulo y texto "
                       "corto. ES LA MEJOR OPCION para listas, ejemplos, "
                       "consejos, pasos, tipos de algo (ganchos, estrategias, "
                       "ideas de contenido). Mientras las muestras, comenta "
                       "por voz solo lo esencial: el detalle ya se lee.",
        "input_schema": {
            "type": "object",
            "properties": {
                "titulo": {"type": "string", "description": "Titulo del panel"},
                "tarjetas": {
                    "type": "string",
                    "description": "Una tarjeta por linea, con el formato "
                                   "'ENCABEZADO | texto de ejemplo'. Maximo 8. "
                                   "Ejemplo:\n"
                                   "PREGUNTA DIRECTA | Sabias que el 90% falla en esto?\n"
                                   "CONTRADICCION | Todo lo que te dijeron es mentira",
                },
            },
            "required": ["titulo", "tarjetas"],
        },
    },
    {
        "name": "abrir_widget",
        "description": "Abre un panel de la pantalla sin cerrar los otros: "
                       "pueden convivir varios. Paneles: 'visor' (imagenes, "
                       "mapas, tarjetas), 'conversacion' (historial de lo "
                       "hablado), 'clima', 'musica'. Tambien acepta 'todos'.",
        "input_schema": {
            "type": "object",
            "properties": {"nombre": {"type": "string",
                                      "description": "visor, conversacion, clima, musica o todos"}},
            "required": ["nombre"],
        },
    },
    {
        "name": "cerrar_widget",
        "description": "Cierra un panel de la pantalla. Acepta 'todos' para "
                       "dejar la pantalla limpia.",
        "input_schema": {
            "type": "object",
            "properties": {"nombre": {"type": "string",
                                      "description": "visor, conversacion, clima, musica o todos"}},
            "required": ["nombre"],
        },
    },
    {
        "name": "mostrar_mapa",
        "description": "Muestra un MAPA DE RELIEVE EN 3D del lugar, con la "
                       "montana y el terreno reales en volumen, girando, y "
                       "etiquetas flotantes de los sitios cercanos. Usalo "
                       "SIEMPRE que hablen de una ciudad, pais, region, "
                       "montana o lugar geografico: es mas impresionante que "
                       "una foto. Puedes usarlo ademas de la galeria.",
        "input_schema": {
            "type": "object",
            "properties": {"lugar": {"type": "string",
                                     "description": "Ciudad, pais o lugar geografico"}},
            "required": ["lugar"],
        },
    },
    {
        "name": "mostrar_clima",
        "description": "Muestra el widget del clima en pantalla (temperatura, "
                       "sensacion, humedad, viento). Usalo SIEMPRE que hablen "
                       "del clima o del tiempo.",
        "input_schema": {
            "type": "object",
            "properties": {"ciudad": {"type": "string",
                                      "description": "Ciudad; omitir para la del usuario"}},
        },
    },
    {
        "name": "mostrar_datos",
        "description": "Muestra un panel de texto con estetica futurista en "
                       "la pantalla. Usalo para listas, cifras, comparativas, "
                       "la agenda del dia o cualquier dato que se entienda "
                       "mejor viendolo escrito.",
        "input_schema": {
            "type": "object",
            "properties": {
                "titulo": {"type": "string", "description": "Titulo corto del panel"},
                "contenido": {"type": "string",
                              "description": "Lineas de texto, separadas con saltos de linea"},
            },
            "required": ["titulo", "contenido"],
        },
    },
    {
        "name": "poner_musica",
        "description": "Pone musica de YouTube en una VENTANA APARTE del "
                       "navegador y la deja sonando. ES LA FORMA NORMAL de "
                       "poner musica: usala cuando el usuario dice 'pon "
                       "musica', 'ponme [cancion]', 'musica de [artista]' o "
                       "'pon algo de [genero]'. Usa mostrar_video SOLO si pide "
                       "verla dentro de la pantalla de Jarvis.",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string",
                                        "description": "Cancion, artista o genero"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "abrir_pagina",
        "description": "Abre una pagina web en el navegador. Acepta nombres "
                       "conocidos (youtube, tiktok, gmail...), dominios o URLs.",
        "input_schema": {
            "type": "object",
            "properties": {"sitio": {"type": "string",
                                     "description": "Nombre del sitio, dominio o URL"}},
            "required": ["sitio"],
        },
    },
    {
        "name": "obtener_hora",
        "description": "Devuelve la fecha y hora actual.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "obtener_clima",
        "description": "Consulta el clima actual. Si el usuario no menciona "
                       "ninguna ciudad, omite el parametro y se usa la suya "
                       f"({CIUDAD}). Nunca preguntes la ciudad por defecto.",
        "input_schema": {
            "type": "object",
            "properties": {"ciudad": {"type": "string",
                                      "description": "Ciudad a consultar. "
                                                     "Omitir para usar la del usuario."}},
        },
    },
    {
        "name": "recordar",
        "description": "Guarda un dato del usuario en la memoria PERMANENTE "
                       "(sobrevive a los reinicios). Usalo cuando el usuario "
                       "comparta algo duradero sobre si mismo (nombre, "
                       "proyectos, gustos, metas, fechas importantes) o pida "
                       "explicitamente que recuerdes algo. Redacta el dato "
                       "completo y claro, por ejemplo: 'Su canal de TikTok "
                       "trata sobre construir a MARK 3'.",
        "input_schema": {
            "type": "object",
            "properties": {"dato": {"type": "string",
                                    "description": "El dato a recordar, redactado completo"}},
            "required": ["dato"],
        },
    },
    {
        "name": "olvidar",
        "description": "Borra de la memoria permanente los datos que "
                       "contengan el texto indicado. Usalo cuando el usuario "
                       "pida olvidar o corregir algo.",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string",
                                        "description": "Palabra o frase a buscar entre los datos guardados"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "agendar_tarea",
        "description": "Agenda una tarea o pendiente del usuario. Convierte "
                       "expresiones como 'manana' o 'el viernes' a fecha "
                       "YYYY-MM-DD usando la fecha actual de DATOS DE AHORA.",
        "input_schema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string", "description": "Que hay que hacer"},
                "fecha": {"type": "string", "description": "YYYY-MM-DD, opcional"},
                "hora": {"type": "string", "description": "HH:MM en 24h, opcional. Si tiene hora, MARK 3 lo recordara por voz."},
            },
            "required": ["texto"],
        },
    },
    {
        "name": "ver_agenda",
        "description": "Lista las tareas y habitos pendientes.",
        "input_schema": {
            "type": "object",
            "properties": {"filtro": {"type": "string",
                                      "enum": ["hoy", "manana", "semana", "todo"],
                                      "description": "Periodo a consultar"}},
        },
    },
    {
        "name": "completar_tarea",
        "description": "Marca una tarea como hecha (buscandola por su texto).",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "eliminar_tarea",
        "description": "Borra una tarea pendiente (buscandola por su texto).",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "crear_habito",
        "description": "Crea un habito DIARIO del usuario (ej. gimnasio, leer, "
                       "grabar video). Con hora, MARK 3 se lo recuerda por voz "
                       "cada dia hasta que lo cumpla.",
        "input_schema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string"},
                "hora": {"type": "string", "description": "HH:MM opcional"},
            },
            "required": ["texto"],
        },
    },
    {
        "name": "marcar_habito",
        "description": "Marca un habito como cumplido HOY y devuelve la racha "
                       "de dias seguidos.",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "eliminar_habito",
        "description": "Borra un habito por su texto.",
        "input_schema": {
            "type": "object",
            "properties": {"busqueda": {"type": "string"}},
            "required": ["busqueda"],
        },
    },
    {
        "name": "control_multimedia",
        "description": "Controla la reproduccion del SISTEMA (Spotify, "
                       "navegador, cualquier reproductor de Windows): play, "
                       "pausa, siguiente, anterior, subir volumen, bajar "
                       "volumen, silenciar.\n"
                       "OJO: la musica que suena en TU PROPIA pantalla se "
                       "quita con cerrar_widget('musica'), no con esto.",
        "input_schema": {
            "type": "object",
            "properties": {"accion": {"type": "string", "description": "La accion de reproduccion"}},
            "required": ["accion"],
        },
    },
    {
        "name": "control_ventana",
        "description": "Minimiza, maximiza, restaura, cierra o trae al frente "
                       "una ventana de Windows. 'objetivo' es el nombre de la "
                       "app o de la ventana (ej. 'chrome', 'word', 'la "
                       "calculadora'). Casos especiales de 'objetivo': dejarlo "
                       "vacio o poner 'esto' actua sobre la ventana que esta "
                       "delante; poner 'todo' minimiza todas (mostrar el "
                       "escritorio). El cierre es el normal de Windows: la app "
                       "puede pedir guardar.",
        "input_schema": {
            "type": "object",
            "properties": {
                "accion": {"type": "string",
                           "enum": ["minimizar", "maximizar", "restaurar",
                                    "enfocar", "cerrar"],
                           "description": "Que hacer con la ventana"},
                "objetivo": {"type": "string",
                             "description": "Nombre de la app/ventana; vacio o "
                                            "'esto' = la de delante; 'todo' = "
                                            "todas"},
            },
            "required": ["accion"],
        },
    },
    {
        "name": "escribir_texto",
        "description": "Escribe texto con el teclado, como si lo tecleara el "
                       "usuario, en la ventana que tenga el foco. Usalo cuando "
                       "el usuario dicta algo para que quede escrito: 'escribe "
                       "...', 'pon en el documento ...', 'redacta y escribelo'. "
                       "IMPORTANTE: si el texto va en un programa concreto, "
                       "pasa 'ventana' (ej. 'word', 'bloc de notas', 'chrome') "
                       "para enfocarlo antes de escribir.",
        "input_schema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string", "description": "Lo que hay que escribir"},
                "ventana": {"type": "string",
                            "description": "App/ventana donde escribir; opcional"},
            },
            "required": ["texto"],
        },
    },
    {
        "name": "pulsar_teclas",
        "description": "Pulsa una tecla o una combinacion: 'enter', 'ctrl+c', "
                       "'ctrl+v', 'ctrl+z', 'ctrl+s', 'alt+tab', 'alt+f4', "
                       "'ctrl+a', 'win+d', 'flecha abajo', 'supr'. Antes de un "
                       "atajo que pueda cerrar o borrar algo, avisa al usuario "
                       "en la misma frase.",
        "input_schema": {
            "type": "object",
            "properties": {"teclas": {"type": "string",
                                      "description": "La tecla o combinacion, ej. 'ctrl+c'"}},
            "required": ["teclas"],
        },
    },
    {
        "name": "mouse",
        "description": "Maneja el mouse: 'clic', 'doble clic', 'clic derecho', "
                       "'clic central', 'scroll arriba', 'scroll abajo', "
                       "'mover'. Opcionalmente x,y para llevar el puntero a esa "
                       "posicion de pantalla antes de actuar.",
        "input_schema": {
            "type": "object",
            "properties": {
                "accion": {"type": "string", "description": "Que hacer con el mouse"},
                "x": {"type": "integer", "description": "Posicion horizontal, opcional"},
                "y": {"type": "integer", "description": "Posicion vertical, opcional"},
            },
            "required": ["accion"],
        },
    },
    {
        "name": "mirar_pantalla",
        "description": "Toma una captura de la pantalla del usuario y TE LA "
                       "MUESTRA para que la veas con tus propios ojos. Usalo "
                       "cuando el usuario pregunta por algo que tiene en "
                       "pantalla: 'que ves', 'lee esto', 'que dice aca', 'que "
                       "error es este', 'mira mi pantalla', 'ayudame con lo "
                       "que estoy viendo'. Despues comenta lo que viste, "
                       "breve.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "mirar_camara",
        "description": "Toma una foto con la webcam y TE LA MUESTRA para que "
                       "la veas. Usalo cuando el usuario dice 'mira por la "
                       "camara', 'que ves', 'quien esta aca', 'mira esto que "
                       "tengo'. Si hay varias camaras, 'indice' elige cual "
                       "(0 = la primera).",
        "input_schema": {
            "type": "object",
            "properties": {"indice": {"type": "integer",
                                      "description": "Numero de camara; 0 por defecto"}},
        },
    },
    {
        "name": "pantalla_jarvis",
        "description": "Controla la PROPIA pantalla de Jarvis (su interfaz "
                       "azul), no la de otros programas. 'minimizar' (o 'modo "
                       "voz'): la manda a la barra de tareas y Jarvis sigue "
                       "escuchando y hablando, sin nada visible. 'ocultar': "
                       "igual, pero sin icono en la barra. 'mostrar': la trae "
                       "de vuelta. Usalo cuando el usuario dice 'minimizate', "
                       "'ocultate', 'modo solo voz', 'quitate de la pantalla', "
                       "'muestrate', 'vuelve'.",
        "input_schema": {
            "type": "object",
            "properties": {"accion": {"type": "string",
                                      "enum": ["minimizar", "ocultar", "mostrar"],
                                      "description": "minimizar, ocultar o mostrar"}},
            "required": ["accion"],
        },
    },
    {
        "name": "minimizar_todo",
        "description": "Minimiza TODAS las ventanas y deja el escritorio a la "
                       "vista. Usalo cuando el usuario dice 'muestra el "
                       "escritorio', 'minimiza todo' o 'oculta todas las "
                       "ventanas'.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "listar_ventanas",
        "description": "Dice que ventanas o programas estan abiertos ahora "
                       "mismo. Usalo si el usuario pregunta que tiene abierto.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

# Mapa nombre -> funcion real
FUNCIONES = {
    "abrir_programa": programas.abrir_programa,
    "listar_programas": programas.listar_programas,
    "buscar_en_internet": buscar_en_internet,
    "obtener_hora": obtener_hora,
    "obtener_clima": obtener_clima,
    "control_multimedia": control_multimedia,
    "control_ventana": ventanas.control_ventana,
    "minimizar_todo": ventanas.minimizar_todo,
    "listar_ventanas": ventanas.listar_ventanas,
    "pantalla_jarvis": pantalla_jarvis,
    "mirar_pantalla": mirar_pantalla,
    "mirar_camara": mirar_camara,
    "escribir_texto": teclado.escribir_texto,
    "pulsar_teclas": teclado.pulsar_teclas,
    "mouse": teclado.mouse,
    "recordar": memoria.guardar_dato,
    "olvidar": memoria.olvidar_dato,
    "poner_musica": poner_musica,
    "abrir_pagina": abrir_pagina,
    "buscar_informacion": buscar_informacion,
    "buscar_archivo": archivos.buscar_archivo,
    "abrir_archivo": archivos.abrir_archivo,
    "abrir_carpeta": archivos.abrir_carpeta,
    "mostrar_imagen": mostrar_imagen,
    "mostrar_video": mostrar_video,
    "mostrar_datos": mostrar_datos,
    "mostrar_galeria": mostrar_galeria,
    "mostrar_tarjetas": mostrar_tarjetas,
    "mostrar_clima": mostrar_clima,
    "mostrar_mapa": mostrar_mapa,
    "abrir_widget": abrir_widget,
    "cerrar_widget": cerrar_widget,
    "agendar_tarea": agenda.agendar_tarea,
    "ver_agenda": agenda.ver_agenda,
    "completar_tarea": agenda.completar_tarea,
    "eliminar_tarea": agenda.eliminar_tarea,
    "crear_habito": agenda.crear_habito,
    "marcar_habito": agenda.marcar_habito,
    "eliminar_habito": agenda.eliminar_habito,
}


def ejecutar(nombre: str, argumentos: dict) -> str:
    """Ejecuta un poder por su nombre con los argumentos que decidio la IA."""
    fn = FUNCIONES.get(nombre)
    if not fn:
        return f"Poder desconocido: {nombre}"
    return fn(**argumentos)
