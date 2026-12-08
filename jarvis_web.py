"""
J.A.R.V.I.S (MARK 3) - interfaz web (HTML + WebGL) con el cerebro y la voz en Python.

La capa visual corre en el motor de Edge (Chromium) dentro de una ventana de
escritorio, asi se pueden usar shaders, bloom y tipografias reales. La logica
(oidos, cerebro, voz) sigue siendo la misma de siempre, en Python.

Ejecutar: doble clic en el icono JARVIS del escritorio (o: python jarvis_web.py)
"""
import json
import os
import random
import subprocess
import sys
import threading
import time

import psutil
import webview
from dotenv import load_dotenv

load_dotenv()

from config import NOMBRE_USUARIO, CIUDAD, PAIS
from registro import log, limpiar
from ears import Ears, PALMADA
from voice import Voice
from jarvis import (detectar_activacion, crear_cerebro, REQUIERE_ACTIVACION,
                    MODO_CONVERSACION_SEG, DESPEDIDAS)

CIUDAD_CLIMA = CIUDAD               # lo que se muestra en pantalla
CIUDAD_CONSULTA = f"{CIUDAD},{PAIS}"  # lo que se le pide al servicio de clima

# Respuesta instantanea: una frase corta pre-generada ("Veamos.", "Enseguida.")
# sonaba de entrada para tapar el tiempo de pensar. Se DESACTIVO porque a veces
# no pegaba con lo que se habia pedido y sonaba incoherente. Ahora Jarvis
# arranca directo con la respuesta real, que igual sale por frases apenas la
# primera esta lista, asi que la espera es minima.
RESPUESTA_INSTANTANEA = False

# La muletilla se elige SEGUN EL CONTEXTO de lo que pediste (pregunta, orden,
# saludo...) y sin repetir las ultimas usadas, para que suene natural.
# Muletillas cortas y NEUTRAS: sirven para cualquier pedido, asi nunca dicen
# algo que no venga al caso. (Antes se elegian por palabras clave y a veces
# no pegaban con lo que se habia pedido.)
MULETILLAS = {
    "pregunta": (
        "Veamos.",
        "Déjeme ver.",
        "Un segundo.",
    ),
    "orden": (
        "Enseguida.",
        "Ahora mismo.",
        "Marchando.",
    ),
    "general": (
        "Un momento.",
        "Muy bien.",
        "Entendido.",
    ),
}
_ultimas_muletillas = []

# ---- Saludo por DOBLE APLAUSO (clap-clap, estilo pelicula) ----
# Se arma en tres partes pre-generadas: saludo segun la hora + frase
# motivadora + pregunta final. Todas cacheadas para que suene al instante.
_TRATO = f"señor {NOMBRE_USUARIO}".strip()
SALUDOS_HORA = {
    "manana": f"Buenos días, {_TRATO}.",
    "tarde": f"Buenas tardes, {_TRATO}.",
    "noche": f"Buenas noches, {_TRATO}.",
}
FRASES_MOTIVADORAS = (
    "Cada día es una nueva oportunidad para construir su imperio.",
    "La constancia de hoy es el éxito de mañana.",
    "Los grandes logros empiezan con pequeñas acciones.",
    "Mientras otros esperan, usted construye.",
    "El único límite es el que usted decida aceptar.",
    "Hoy es un excelente día para avanzar hacia sus metas.",
    "La disciplina lo está llevando exactamente a donde quiere llegar.",
    "Un paso más hoy, una meta menos mañana.",
)
PREGUNTAS_FINALES = (
    "¿En qué puedo ayudarle?",
    "¿En qué le asisto hoy?",
    "¿Qué necesita de mí?",
)


def saludo_por_hora() -> str:
    h = time.localtime().tm_hour
    if 5 <= h < 12:
        return SALUDOS_HORA["manana"]
    if 12 <= h < 19:
        return SALUDOS_HORA["tarde"]
    return SALUDOS_HORA["noche"]


def saludo_completo() -> tuple:
    """Las tres partes del saludo de pelicula (se dispara con clap-clap o
    diciendo solo 'Jarvis' / 'Mark tres' sin ningun pedido)."""
    return (saludo_por_hora(),
            random.choice(FRASES_MOTIVADORAS),
            random.choice(PREGUNTAS_FINALES))


def elegir_muletilla(pedido: str) -> str | None:
    """Elige la muletilla que mejor pega con el pedido, sin repetirse.

    Para saludos y agradecimientos devuelve None: ahi la muletilla seria una
    respuesta en si misma y el cerebro terminaria saludando dos veces.
    """
    t = f" {pedido.lower().strip()} "

    if "gracias" in t or any(p in t for p in (
            " hola ", " buenas ", " buenos dias ", " buenos días ",
            " que tal ", " qué tal ", " como estas ", " cómo estás ")):
        return None
    if any(p in t for p in (" abre ", " abri ", " abrí ", " pon ", " poné ",
                              " pausa ", " sube ", " subí ", " baja ", " bajá ",
                              " reproduce ", " busca ", " buscá ", " recuerda ",
                              " recordá ", " anota ", " anotá ", " olvida ",
                              " apaga ", " escribe ", " crea ", " genera ",
                              " dame ", " hazme ", " manda ")):
        tipo = "orden"
    elif any(p in t for p in (" que ", " qué ", " cual ", " cuál ", " como ",
                              " cómo ", " cuando ", " cuándo ", " donde ",
                              " dónde ", " quien ", " quién ", " cuanto ",
                              " cuánto ", " por que ", " por qué ", " sabes ",
                              " dime ", " decime ", " explicame ", " explícame ")):
        tipo = "pregunta"
    else:
        tipo = "general"

    opciones = [m for m in MULETILLAS[tipo] if m not in _ultimas_muletillas]
    if not opciones:
        opciones = list(MULETILLAS[tipo])
    m = random.choice(opciones)
    _ultimas_muletillas.append(m)
    del _ultimas_muletillas[:-3]     # recuerda las ultimas 3 para no repetir
    return m
RUTA_HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "web", "mark1.html")


class Puente:
    """Metodos que el HTML puede llamar (window.pywebview.api.*).

    IMPORTANTE: los atributos deben empezar con guion bajo. pywebview expone
    a JavaScript todo atributo publico de esta clase, y si guardamos aca el
    objeto ventana entra a recorrerlo hacia adentro y provoca una recursion
    infinita que termina tumbando la aplicacion.
    """

    def __init__(self):
        self._ventana = None
        self._escuchar_ya = threading.Event()

    def salir(self):
        if self._ventana:
            self._ventana.destroy()

    def escuchar_ya(self):
        """Boton del microfono: habla sin decir la palabra de activacion."""
        self._escuchar_ya.set()
        return True

    def abrir(self, que):
        """Los items del menu abren la herramienta de Windows correspondiente."""
        destinos = {
            "sistema": "taskmgr",
            "archivos": "explorer",
            "red": "ms-settings:network",
            "dispositivos": "devmgmt.msc",
            "seguridad": "windowsdefender:",
            "config": "ms-settings:",
            "audio": "ms-settings:sound",
        }
        destino = destinos.get(que)
        if not destino:
            return False
        try:
            subprocess.Popen(destino, shell=True)
            return True
        except Exception:
            return False


class MarkUno:
    def __init__(self, en_ventana=False):
        self.puente = Puente()
        if en_ventana:
            # Modo ventana: para usarlo encima de un escritorio Rainmeter.
            self.ventana = webview.create_window(
                "J.A.R.V.I.S — MARK 3", RUTA_HTML, js_api=self.puente,
                width=1180, height=720, background_color="#01030a",
                frameless=True, easy_drag=True, on_top=True,
            )
        else:
            self.ventana = webview.create_window(
                "J.A.R.V.I.S — MARK 3", RUTA_HTML, js_api=self.puente,
                fullscreen=True, background_color="#01030a", frameless=True,
            )
        self.puente._ventana = self.ventana
        self.vivo = True
        self._voz_nombre = "SISTEMA"
        self._voz_detalle = "Iniciando"
        self.ventana.events.closed += self._al_cerrar

    def _al_cerrar(self):
        self.vivo = False

    # ---------- comunicacion con la pagina ----------

    def js(self, funcion, *args):
        """Llama una funcion JavaScript de la pagina de forma segura."""
        if not self.vivo:
            return
        try:
            params = ", ".join(json.dumps(a) for a in args)
            self.ventana.evaluate_js(f"{funcion}({params})")
        except Exception:
            pass

    def estado(self, e):
        self.js("setEstado", e)

    def log(self, quien, texto):
        self.js("addLog", quien, texto)

    def mostrar_visual(self, tipo, datos):
        """Lo llaman las herramientas para ilustrar en la pantalla."""
        # Ordenes de abrir/cerrar paneles, no contenido
        if tipo == "__abrir__":
            self.js("abrirWidget", datos.get("widget", ""))
            return
        if tipo == "__cerrar__":
            self.js("cerrarWidget", datos.get("widget", ""))
            return
        self.js("mostrarVisual", tipo, datos)

    def limpiar_visual(self):
        self.js("limpiarVisual")

    def control_pantalla_propia(self, accion: str) -> bool:
        """Lo llaman las herramientas: Jarvis se minimiza / oculta / vuelve.

        'minimizar' la manda a la barra de tareas (sigue escuchando y hablando,
        y se recupera con un clic). 'ocultar' la saca hasta de la barra.
        """
        if not self.vivo or not self.ventana:
            return False
        try:
            a = (accion or "").strip().lower()
            if a in ("minimizar", "minimize"):
                self.ventana.minimize()
            elif a in ("ocultar", "hide", "esconder"):
                self.ventana.hide()
            elif a in ("mostrar", "show", "restaurar", "restore", "volver"):
                try:
                    self.ventana.restore()
                except Exception:
                    pass
                try:
                    self.ventana.show()
                except Exception:
                    pass
            else:
                return False
            return True
        except Exception:
            return False

    # ---------- datos del sistema ----------

    def hilo_datos(self):
        """Alimenta todos los paneles con datos reales del equipo."""
        ultimo_clima = 0.0
        net_ant = psutil.net_io_counters()
        t_ant = time.time()

        while self.vivo:
            try:
                m = psutil.virtual_memory()
                cpu = psutil.cpu_percent(interval=None)

                # Uso de red: KB/s combinando subida y bajada
                net = psutil.net_io_counters()
                ahora = time.time()
                dt = max(0.001, ahora - t_ant)
                kb = ((net.bytes_sent - net_ant.bytes_sent) +
                      (net.bytes_recv - net_ant.bytes_recv)) / 1024.0 / dt
                net_ant, t_ant = net, ahora

                self.js("setStats", cpu, m.percent,
                        psutil.disk_usage("C:/").percent,
                        min(100.0, kb / 8.0))          # escala de 0 a 100 para la grafica

                # Monitoreo
                frec = psutil.cpu_freq()
                self.js("setMonitor",
                        round(frec.current / 1000.0, 2) if frec else 0,
                        round(frec.max / 1000.0, 2) if frec and frec.max else 0,
                        psutil.cpu_count(logical=True),
                        len(psutil.pids()),
                        round(kb, 1))

                # Informacion / pie
                seg = int(time.time() - psutil.boot_time())
                dias, resto = divmod(seg, 86400)
                horas, resto = divmod(resto, 3600)
                uptime = f"{dias} días, {horas} horas, {resto // 60} min"

                bat = psutil.sensors_battery()
                bat_txt = f"{bat.percent:.0f}%" if bat else "CORRIENTE"

                conec = "OPTIMA"
                try:
                    if not any(s.isup for n, s in psutil.net_if_stats().items()
                               if n.lower() not in ("loopback pseudo-interface 1",)):
                        conec = "SIN RED"
                except Exception:
                    pass

                self.js("setInfo", uptime, self._voz_nombre,
                        self._voz_detalle, conec, bat_txt)
            except Exception:
                pass

            if time.time() - ultimo_clima > 600:
                ultimo_clima = time.time()
                try:
                    import requests
                    # %p = precipitacion. (%v no existe en wttr.in y devuelve
                    # el codigo literal en vez de un valor.)
                    r = requests.get(
                        f"https://wttr.in/{CIUDAD_CONSULTA}"
                        "?format=%t|%C|%h|%w|%p|%f&lang=es",
                        timeout=8)
                    p = [x.strip() for x in r.text.strip().split("|")]
                    while len(p) < 6:
                        p.append("—")
                    self.js("setClima", p[0].replace("+", ""), p[1], p[2],
                            p[3], p[4], p[5].replace("+", ""), CIUDAD_CLIMA)
                except Exception:
                    self.js("setClima", "--", "sin conexión", "—", "—", "—",
                            "—", CIUDAD_CLIMA)
            time.sleep(1)

    # ---------- bucle principal de Jarvis ----------

    def hilo_jarvis(self):
        time.sleep(0.5)   # deja que la pagina termine de cargar
        despedida_pedida = False
        try:
            self.estado("iniciando")
            self.log("sys", "Inicializando sistemas...")

            voz = Voice()

            # El cerebro se crea en paralelo mientras el microfono calibra:
            # son dos esperas independientes, asi se solapan.
            resultado = {}

            def _crear_cerebro():
                try:
                    resultado["ok"] = crear_cerebro()
                except Exception as e:
                    resultado["error"] = e

            hilo_cerebro = threading.Thread(target=_crear_cerebro, daemon=True)
            hilo_cerebro.start()

            # Precarga el clima en segundo plano, asi la primera pregunta sobre
            # el tiempo no espera a la red.
            import tools as _t
            threading.Thread(target=_t.obtener_clima, daemon=True).start()

            # Las herramientas ya pueden ilustrar en la pantalla
            _t.registrar_visor(self.mostrar_visual)
            # ...y pedirle a Jarvis que se minimice / oculte / vuelva
            _t.registrar_pantalla_propia(self.control_pantalla_propia)

            # Pre-genera todas las frases fijas para que suenen al instante.
            # Solo la primera vez tarda (despues quedan cacheadas en disco).
            def _pregenerar_muletillas():
                for grupo in MULETILLAS.values():
                    for m in grupo:
                        voz.pregenerar(m)
                for m in SALUDOS_HORA.values():
                    voz.pregenerar(m)
                for m in FRASES_MOTIVADORAS + PREGUNTAS_FINALES:
                    voz.pregenerar(m)
                voz.pregenerar("¿Sí, señor?")
                log("muletillas y saludos pre-generados")

            threading.Thread(target=_pregenerar_muletillas, daemon=True).start()

            # Manda el nivel del microfono al HUD (limitado a ~12 por segundo
            # para no saturar el puente con JavaScript).
            ultimo = [0.0]

            def reportar_nivel(v):
                ahora = time.time()
                if ahora - ultimo[0] >= 0.08:
                    ultimo[0] = ahora
                    self.js("setNivel", round(float(v), 3))

            oidos = Ears(nivel_callback=reportar_nivel)

            log("esperando al cerebro...")
            hilo_cerebro.join(timeout=30)
            if "error" in resultado:
                raise resultado["error"]
            if "ok" not in resultado:
                raise RuntimeError("el cerebro tardo demasiado en iniciar")
            cerebro, modo = resultado["ok"]
            log(f"cerebro listo: {modo}")

            detalle = {"fish": "Fish Audio", "elevenlabs": "ElevenLabs",
                       "windows": "Voz de Windows"}.get(voz.mode, voz.mode)
            self._voz_nombre = "SISTEMA"
            self._voz_detalle = f"{detalle} · cerebro {modo}"
            self.log("sys", f"Sistema iniciado — voz {detalle}, cerebro {modo}")
            if REQUIERE_ACTIVACION:
                self.log("sys", "Deci 'Mark tres' o 'Jarvis' para activarme.")

            self.estado("saludando")
            log("reproduciendo saludo...")
            voz.say("Sistemas en linea. A sus ordenes, senor."
                    if modo == "inteligente" else
                    "Sistemas en linea, en modo basico. A sus ordenes, senor.")
            log("saludo terminado — entrando al bucle de escucha")

            conversacion_hasta = 0.0

            import agenda as _ag

            while self.vivo:
                # Recordatorios vencidos: se anuncian por voz entre escuchas
                # (nunca mientras el microfono esta grabando, para no pisarse).
                try:
                    for aviso in _ag.recordatorios_pendientes():
                        log(f"RECORDATORIO: {aviso}")
                        self.estado("saludando")
                        self.log("jarvis", aviso)
                        voz.say(aviso)
                except Exception as e:
                    log(f"ERROR en recordatorios: {e}")

                # Cada vuelta va protegida: si algo falla se avisa y se sigue
                # escuchando, en vez de cerrar la aplicacion.
                try:
                    self.estado("escuchando")
                    texto = oidos.listen()
                except Exception as e:
                    self.log("sys", f"Error escuchando: {e}")
                    log(f"ERROR en listen(): {type(e).__name__}: {e}")
                    time.sleep(1)
                    continue

                if not self.vivo:
                    break
                if not texto:
                    continue

                # DOBLE APLAUSO: saludo de pelicula y queda atento.
                if texto == PALMADA:
                    self.estado("saludando")
                    partes = saludo_completo()
                    self.log("jarvis", " ".join(partes))
                    for p in partes:
                        voz.say(p)
                    # Queda en modo conversacion: hablale sin decir su nombre
                    conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
                    continue

                self.log("tu", texto)
                tmin = texto.lower()
                _a, _r = detectar_activacion(tmin)
                log(f"ACTIVACION: {'SI' if _a else 'NO'}  pedido={_r!r}")

                if any(d in tmin for d in DESPEDIDAS):
                    self.estado("saludando")
                    voz.say("Hasta pronto, senor.")
                    despedida_pedida = True
                    break

                # Si apretaste el boton del microfono, este pedido entra
                # directo aunque no digas la palabra de activacion.
                por_boton = self.puente._escuchar_ya.is_set()
                if por_boton:
                    self.puente._escuchar_ya.clear()

                en_conv = time.time() < conversacion_hasta or por_boton
                if not REQUIERE_ACTIVACION:
                    pedido = texto.strip()
                elif en_conv:
                    ok, resto = detectar_activacion(texto)
                    pedido = resto if ok else texto.strip()
                else:
                    ok, resto = detectar_activacion(texto)
                    if not ok:
                        self.log("sys", "(ignorado: falta la palabra de activacion)")
                        continue
                    pedido = resto

                if not pedido:
                    # Dijo solo 'Jarvis' / 'Mark tres', sin pedido.
                    self.estado("saludando")
                    if time.time() < conversacion_hasta:
                        # Ya estaban conversando: basta un reconocimiento corto
                        voz.say("¿Sí, señor?")
                    else:
                        # Invocado en frio: mismo saludo que el doble aplauso
                        partes = saludo_completo()
                        self.log("jarvis", " ".join(partes))
                        for p in partes:
                            voz.say(p)
                    conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
                    continue

                try:
                    self.limpiar_visual()   # pantalla limpia para el pedido nuevo
                    _t.reiniciar_ilustrado()
                    self.estado("pensando")
                    t0 = time.time()
                    primera = [True]

                    # Respuesta instantanea: la muletilla (ya cacheada) suena
                    # AHORA en un hilo aparte, tapando el tiempo de pensar.
                    hilo_mule = None
                    mule = None
                    if RESPUESTA_INSTANTANEA and voz.mode == "fish":
                        mule = elegir_muletilla(pedido)
                    if mule:
                        hilo_mule = threading.Thread(target=voz.say,
                                                     args=(mule,), daemon=True)
                        hilo_mule.start()
                        log(f"MULETILLA ({mule!r}) sonando en "
                            f"{time.time() - t0:.2f}s")

                    def al_empezar(frase):
                        # Espera a que la muletilla termine para no pisarse
                        if hilo_mule is not None:
                            hilo_mule.join()
                        # La primera frase marca cuando empieza la respuesta real
                        if primera[0]:
                            primera[0] = False
                            log(f"PRIMERA VOZ en {time.time() - t0:.2f}s")
                            self.estado("hablando")
                        self.log("jarvis", frase)

                    # Mientras habla, otro hilo escucha por si lo interrumpis.
                    voz.reanudar()
                    parar_vig = threading.Event()
                    threading.Thread(
                        target=oidos.vigilar_interrupcion,
                        args=(parar_vig, voz.detener), daemon=True).start()

                    try:
                        if hasattr(cerebro, "pensar_en_frases"):
                            respuesta = voz.decir_frases(
                                cerebro.pensar_en_frases(pedido, preambulo=mule),
                                al_empezar)
                        else:
                            respuesta = cerebro.pensar(pedido)
                            if hilo_mule is not None:
                                hilo_mule.join()
                            self.log("jarvis", respuesta)
                            self.estado("hablando")
                            voz.say(respuesta)
                    finally:
                        parar_vig.set()

                    if voz.interrumpido:
                        log("respuesta cortada por interrupcion")
                        voz.reanudar()

                    log(f"RESPUESTA COMPLETA en {time.time() - t0:.2f}s")

                    # (Antes habia una "red de seguridad": si el cerebro no
                    # mostraba nada, esto buscaba imagenes del tema por su
                    # cuenta. Se quito porque llenaba la pantalla con cosas que
                    # el senor no habia pedido. Ahora solo se ilustra cuando el
                    # cerebro lo decide de forma explicita.)

                    conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
                except Exception as e:
                    self.log("sys", f"Error: {e}")
                    self.estado("saludando")
                    voz.say("Disculpe senor, tuve un problema al procesar eso.")

        except Exception as e:
            # Falla al inicializar (microfono, clave, red...). Se muestra en
            # pantalla y la ventana SIGUE ABIERTA para que se pueda leer.
            self.log("sys", f"Error al iniciar: {e}")
            self._voz_detalle = "Error — ver notificaciones"
            self.estado("dormido")
            return
        finally:
            self.estado("dormido")

        # Solo se cierra si el usuario pidio despedirse.
        if despedida_pedida:
            time.sleep(0.6)
            try:
                self.ventana.destroy()
            except Exception:
                pass

    def arrancar(self):
        limpiar()
        log("JARVIS MARK 3 arrancando")

        def al_iniciar():
            threading.Thread(target=self.hilo_datos, daemon=True).start()
            threading.Thread(target=self.hilo_jarvis, daemon=True).start()

        # private_mode=True: sin perfil persistente. Con el perfil guardado,
        # el motor de Edge cacheaba mark1.html y seguia mostrando la interfaz
        # vieja aunque el archivo ya estuviera actualizado.
        webview.start(al_iniciar, private_mode=True)


if __name__ == "__main__":
    # python jarvis_web.py --ventana   -> ventana flotante (para usar con Rainmeter)
    # python jarvis_web.py             -> pantalla completa
    MarkUno(en_ventana="--ventana" in sys.argv).arrancar()
