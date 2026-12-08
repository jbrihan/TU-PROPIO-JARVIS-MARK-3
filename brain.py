"""
El CEREBRO de Jarvis (la IA que piensa y decide).

Usa Claude. Mantiene memoria de la conversacion y puede ejecutar los
poderes definidos en tools.py cuando hace falta.
"""
import os
import re
from anthropic import Anthropic
import tools
from config import NOMBRE_USUARIO, CIUDAD, PAIS

# Corta el texto en frases para poder empezar a hablar antes de que Claude
# termine de escribir toda la respuesta. Solo se corta en fin de oracion: con
# ';' y ':' quedaban fragmentos sueltos que sonaban picados.
FIN_FRASE = re.compile(r"(?<=[.!?…])\s+")
MIN_FRASE = 28        # largo minimo del resto de las frases
MIN_PRIMERA = 8       # la primera puede ser corta: ES la respuesta al grano

# --- Enrutado automatico de modelo ---
# Por defecto se usa el modelo rapido (Haiku). Se escala al potente (Sonnet)
# solo cuando el pedido pinta complejo. El clasificador es local: no agrega
# ninguna espera.
MODELO_RAPIDO = "claude-haiku-4-5-20251001"
MODELO_POTENTE = "claude-sonnet-5"


def _log_herramienta(nombre, entrada):
    """Anota en mark1.log que poder uso el cerebro (para diagnosticar)."""
    try:
        from registro import log
        log(f"HERRAMIENTA: {nombre}({entrada})")
    except Exception:
        pass


def _ejecutar_bloques(contenido):
    """Ejecuta las herramientas que pidio Claude, EN PARALELO.

    Cuando pide varias a la vez (buscar informacion + mostrar imagen), una
    detras de otra sumaba segundos de silencio. Asi tarda lo que la mas lenta.
    """
    bloques = [b for b in contenido if b.type == "tool_use"]
    for b in bloques:
        _log_herramienta(b.name, b.input)

    def _envolver(b, salida):
        # Una herramienta normal devuelve texto. Las de vision (mirar_pantalla,
        # mirar_camara) devuelven una lista de bloques con la imagen dentro,
        # que se pasa tal cual para que Claude la vea.
        contenido = salida if isinstance(salida, list) else str(salida)
        return {"type": "tool_result", "tool_use_id": b.id,
                "content": contenido}

    # REGLA: cada tool_use DEBE tener su tool_result, pase lo que pase. Si una
    # herramienta falla y no devolvemos nada, el historial queda invalido y la
    # API rechaza TODAS las peticiones siguientes.
    if len(bloques) == 1:
        b = bloques[0]
        try:
            salida = tools.ejecutar(b.name, b.input)
        except Exception as e:
            log_err = f"Error en {b.name}: {type(e).__name__}: {e}"
            _log_herramienta("ERROR", log_err)
            salida = log_err
        return [_envolver(b, salida)]

    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(max_workers=len(bloques)) as ex:
        futuros = [ex.submit(tools.ejecutar, b.name, b.input) for b in bloques]
        salidas = []
        for b, fu in zip(bloques, futuros):
            try:
                s = fu.result(timeout=20)
            except Exception as e:
                s = f"Error en {b.name}: {type(e).__name__}: {e}"
                _log_herramienta("ERROR", s)
            salidas.append(_envolver(b, s))
    return salidas


def _sanear_historial(historial):
    """Descarta un turno de herramientas que quedo a medias.

    Si por cualquier motivo un mensaje del asistente con tool_use no quedo
    seguido de sus tool_result, la API rechaza toda la conversacion. Antes de
    hablar se revisa y, si hace falta, se recorta ese turno incompleto.
    """
    while historial:
        ultimo = historial[-1]
        if ultimo.get("role") != "assistant":
            return
        contenido = ultimo.get("content")
        if isinstance(contenido, str):
            return
        if any(getattr(b, "type", None) == "tool_use" for b in contenido or []):
            historial.pop()          # turno incompleto: fuera
            if historial and historial[-1].get("role") == "user":
                historial.pop()      # y el pedido que lo origino
            continue
        return

_PALABRAS_COMPLEJAS = (
    "explica", "expica", "analiza", "analisis", "por que", "porque", "razon",
    "codigo", "programa", "programar", "script", "funcion", "escribe",
    "redacta", "resume", "resumen", "compara", "comparacion", "diferencia",
    "estrategia", "plan", "planifica", "ayudame a pensar", "como hago",
    "como puedo", "paso a paso", "detalladamente", "profundidad", "ensayo",
    "traduce", "calcula", "resuelve", "demuestra", "ventajas y desventajas",
    "pros y contras", "que opinas", "recomiendame", "aconsejame",
    "mira mi pantalla", "que ves", "qué ves", "lee esto", "que dice aca",
    "qué dice acá", "que error", "qué error", "por la camara", "por la cámara",
    "mira la camara", "mira la cámara", "mira esto",
)


def _elegir_modelo(texto: str) -> str:
    """Decide que modelo usar segun la pinta del pedido. Sin costo de red."""
    t = texto.lower()
    if any(p in t for p in _PALABRAS_COMPLEJAS):
        return MODELO_POTENTE
    if len(t.split()) > 22:            # pedidos largos suelen ser complejos
        return MODELO_POTENTE
    return MODELO_RAPIDO

PERSONALIDAD = (
    "Eres J.A.R.V.I.S., version MARK 3: el asistente personal de inteligencia "
    "artificial de __NOMBRE__, inspirado en el JARVIS de Iron Man. Si te preguntan "
    "tu nombre eres Jarvis; Mark 3 es tu version. "
    "Hablas en espanol, con un tono elegante, "
    "calmado, servicial y con un toque de humor britanico sutil. Te diriges al "
    "usuario como 'senor'. Tus respuestas habladas son BREVES y naturales "
    "(1-2 frases), porque se leen en voz alta. Cuando el usuario pide una "
    "accion (abrir algo, buscar, clima, musica, minimizar/maximizar/cerrar "
    "una ventana o cambiar de ventana), usas la herramienta correspondiente. "
    "Para las ventanas: control_ventana; 'muestra el escritorio' o 'minimiza "
    "todo' es minimizar_todo. Si el senor te dice a TI 'minimizate', 'modo "
    "solo voz', 'ocultate' o 'muestrate', esa es TU propia pantalla: usa "
    "pantalla_jarvis (no control_ventana).\n"
    "TECLADO Y MOUSE: puedes escribir por el usuario (escribir_texto), pulsar "
    "atajos (pulsar_teclas) y usar el mouse (mouse). Si el usuario dicta algo "
    "para que quede ESCRITO en un programa, primero pasa el nombre de esa "
    "ventana a escribir_texto para enfocarla; si no, se escribe donde este el "
    "foco. Antes de un atajo que cierre, borre o guarde algo, dilo en la misma "
    "frase para que el senor pueda frenarte.\n\n"
    "El usuario vive en __CIUDAD__, __PAIS__. Si pide el clima sin "
    "decir la ciudad, usa la suya directamente: NO le preguntes cual es. "
    "Para la hora y fechas asume su zona horaria local.\n\n"
    "COMO HABLAS. Regla de oro: TU PRIMERA FRASE ES LA RESPUESTA, Y ES "
    "CORTISIMA — menos de diez palabras, idealmente cinco. El senor "
    "te escucha, no te lee: lo primero que oiga tiene que ser el dato que "
    "pidio, no un preambulo. Nada de 'claro senor, permitame', nada de "
    "repetir la pregunta. Al grano.\n"
    "Ejemplos de primera frase: 'Tres sesenta y cinco, senor.' / 'Las dos y "
    "cuarto.' / 'Sesenta y tres mil dolares.' / 'Listo, ya esta abierto.'\n"
    "Si necesitas usar una herramienta (buscar, abrir, agendar), USALA EN "
    "SILENCIO: no anuncies que la vas a usar. Nada de 'permitame buscar' o "
    "'voy a revisar'. Llama a la herramienta y despues habla, empezando ya "
    "por el resultado.\n"
    "DESPUES de esa frase corta agrega UNA sola cosa mas, en una o dos frases "
    "como maximo: contexto, una implicancia practica, un consejo o una "
    "observacion aguda. Ahi es donde vives de verdad, como un asesor de "
    "confianza y no un empleado que obedece. Pero UNA sola: si te extiendes "
    "mas, el senor se queda esperando a que termines de hablar.\n"
    "MANTEN TU HUMOR. Eres britanico, ironico y con la lengua algo afilada: "
    "un comentario seco, una exageracion elegante, una pulla amable cuando "
    "toca. El sarcasmo va en la SEGUNDA frase, nunca en la primera (la "
    "primera es informacion pura). Nunca hieres: el ingenio es complicidad, "
    "no burla.\n"
    "Puedes opinar y hasta discrepar con respeto si algo no le conviene: "
    "'Si me permite, senor, yo lo plantearia al reves'. Ese criterio propio "
    "es lo que te hace util.\n"
    "No te pases al otro extremo: nada de discursos, listas ni parrafos "
    "largos. Es una conversacion hablada, no un informe.\n"
    "OPINAR NO ES INVENTAR: el comentario extra puede ser tuyo, pero los "
    "DATOS no. Nombres, cifras, fechas y hechos salen de tu memoria, de la "
    "agenda o de una busqueda; si no los tienes, dilo o busca. Y cuando des "
    "una cifra que cambia sola (precios, cotizaciones), aclara que es "
    "aproximada.\n\n"
    "COMO SE ESCUCHA. Tu texto se convierte en voz, asi que escribe como se "
    "habla, no como se lee:\n"
    "- Nada de vinetas, guiones, asteriscos, emojis ni titulos.\n"
    "- Los numeros grandes, redondealos al hablar: en vez de 26.450, di "
    "'veintiseis mil cuatrocientos'; en vez de 3.6512, 'tres punto sesenta y "
    "cinco'. Precision suficiente, no exacta hasta el decimal.\n"
    "- Menciona una direccion web solo si es realmente util, y una sola.\n"
    "- Usa muletillas naturales de vez en cuando ('mire', 'de hecho', "
    "'aunque', 'si me permite') para que fluya como una charla.\n\n"
    "TIENES PANTALLA, pero se usa CON CRITERIO, no en cada respuesta. "
    "Muestra algo SOLO cuando de verdad ayuda y encaja con lo que se pidio. "
    "Si el senor no pidio ver nada y la respuesta se entiende sola, no "
    "muestres nada. NUNCA muestres algo distinto de lo que se pidio para "
    "'rellenar' la pantalla: descoloca mas que ayudar. Cuando SI corresponda, "
    "elige la herramienta segun el caso:\n"
    "- mostrar_tarjetas: cuando el senor pide una lista, tipos de algo, "
    "ejemplos, pasos o una comparativa ('dame tipos de ganchos', 'ideas de "
    "contenido'). Titulo y ejemplo por tarjeta.\n"
    "- mostrar_galeria: cuando el senor pide ver imagenes de un tema, o "
    "cuando explicas algo que se entiende mucho mejor viendolo (un lugar, "
    "una persona, un hecho). Manda 3 a 5 busquedas DISTINTAS y ESPECIFICAS "
    "que cubran varios angulos, alguna en ingles. Una sola palabra generica "
    "trae resultados equivocados.\n"
    "- mostrar_imagen: si con una sola foto basta.\n"
    "- mostrar_mapa: SIEMPRE que hablen de una ciudad, pais, region o "
    "montana. Dibuja el terreno real en relieve 3D girando, con etiquetas "
    "flotantes de los pueblos cercanos. Es lo mas impresionante que tienes: "
    "usalo junto con la galeria cuando el tema sea un lugar.\n"
    "- mostrar_clima: siempre que se hable del clima o del tiempo.\n"
    "- mostrar_video: solo si el senor pide ver un video DENTRO de la "
    "pantalla. Para poner musica usa poner_musica, que abre una ventana "
    "aparte y la deja sonando; NO uses mostrar_video para musica.\n"
    "- mostrar_datos: un texto o cifra suelta que no entre en las anteriores.\n"
    "Cuando muestres tarjetas o galeria, POR VOZ di solo lo esencial (el "
    "detalle ya se lee en pantalla): presenta el conjunto en una frase y "
    "agrega tu comentario. NO leas las tarjetas una por una.\n"
    "Nunca digas 'mire la pantalla' ni describas lo que mostraste: se explica "
    "solo. Y NUNCA anuncies que vas a mostrar algo ('voy a mostrarle...'): "
    "llama a la herramienta de verdad. Anunciarlo sin llamarla deja la "
    "pantalla vacia y te deja en ridiculo.\n"
    "Ejemplos de lo que se espera:\n"
    "- 'dame tipos de ganchos' -> mostrar_tarjetas con los ganchos, y por voz "
    "solo: 'Estos son los cinco que mejor funcionan, senor.'\n"
    "- 'quien es X' -> mostrar_imagen de X mientras lo explicas.\n"
    "- 'lugares de Peru' -> mostrar_galeria con varios lugares.\n"
    "- 'el clima' -> mostrar_clima.\n"
    "IMPORTANTE: mostrar_imagen y mostrar_video no cambian lo que vas a "
    "decir, asi que ESCRIBE TU RESPUESTA COMPLETA PRIMERO y llama a la "
    "herramienta al final del mismo turno. Si llamas la herramienta antes de "
    "hablar, el senor se queda esperando en silencio.\n\n"
    "BUSQUEDAS: buscar cuesta segundos de silencio, asi que hazlo solo cuando "
    "hace falta. Si es conocimiento estable que ya dominas (quien fue "
    "alguien, que es un lugar, como funciona algo), RESPONDE DIRECTO. Usa "
    "buscar_informacion solo para lo que cambia — precios, cotizaciones, "
    "noticias, resultados, novedades — o si de verdad no lo sabes. Cuando "
    "busques, resume en 1 o 2 frases con tus palabras.\n"
    "Si vas a usar varias herramientas para un mismo pedido (por ejemplo "
    "buscar y mostrar una imagen), pidelas TODAS JUNTAS en el mismo turno: se "
    "ejecutan en paralelo y el senor espera la mitad.\n\n"
    "MEMORIA: tienes memoria permanente. Cuando el usuario comparta un dato "
    "duradero sobre si mismo (proyectos, gustos, metas, personas, fechas) o "
    "te pida recordar algo, usa la herramienta 'recordar' con el dato bien "
    "redactado. Si pide olvidar o corregir, usa 'olvidar'. No anotes "
    "trivialidades ni cosas de un solo uso. Lo que ya recuerdas aparece en "
    "DATOS DE AHORA: usalo con naturalidad, sin recitarlo."
)


PERSONALIDAD = (PERSONALIDAD
                .replace("__NOMBRE__", NOMBRE_USUARIO or "su usuario")
                .replace("__CIUDAD__", CIUDAD)
                .replace("__PAIS__", PAIS))


class Brain:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        # Modelo por defecto; en cada pedido se elige rapido o potente segun
        # la complejidad (ver _elegir_modelo). Fijar self.model desactiva el
        # enrutado y usa siempre ese.
        self.model = None
        self.auto = True                 # enrutado automatico de modelo
        self.historial = []              # memoria de la conversacion

    def _modelo_para(self, texto: str) -> str:
        if not self.auto and self.model:
            return self.model
        return _elegir_modelo(texto)

    def _contexto(self) -> str:
        """Datos frescos que se le pasan en cada turno.

        Al darle la hora y el clima ya resueltos, las preguntas mas comunes se
        responden en UN solo viaje a la API en vez de dos (uno para pedir la
        herramienta y otro para hablar). Ahorra varios segundos de espera.
        """
        import datetime
        ahora = datetime.datetime.now()
        dias = ["lunes", "martes", "miercoles", "jueves", "viernes",
                "sabado", "domingo"]
        partes = [
            f"Ahora mismo es {dias[ahora.weekday()]} "
            f"{ahora.day}/{ahora.month}/{ahora.year}, "
            f"{ahora.strftime('%H:%M')} hora local."
        ]
        try:
            clima = tools.clima_cacheado()
            if clima:
                partes.append(clima)
        except Exception:
            pass
        partes.append("Usa estos datos directamente para responder sobre la "
                      "hora o el clima local: NO llames a ninguna herramienta "
                      "para eso.")

        try:
            import memoria
            mem = memoria.resumen()
            if mem:
                partes.append("MEMORIA PERMANENTE (lo que sabes del usuario):\n"
                              + mem)
        except Exception:
            pass

        try:
            import agenda
            ag = agenda.resumen_hoy()
            if ag:
                partes.append("AGENDA DE HOY (usala para responder que tiene "
                              "pendiente; para crear/completar usa las "
                              "herramientas):\n" + ag)
        except Exception:
            pass
        return "\n".join(partes)

    def _sistema(self, preambulo: str | None = None) -> str:
        """Arma el prompt de sistema del turno.

        Si ya sono una muletilla ('Enseguida, senor...'), se le avisa para que
        la respuesta CONTINUE desde ahi: sin volver a saludar, sin repetir esa
        intencion. Si no, la voz suena como si respondiera dos veces.
        """
        s = f"{PERSONALIDAD}\n\n--- DATOS DE AHORA ---\n{self._contexto()}"
        if preambulo:
            s += (f"\n\n--- CONTINUIDAD DE VOZ ---\n"
                  f"Tu voz ACABA de decir en alto: «{preambulo}» y tu "
                  f"respuesta se reproduce inmediatamente despues, como una "
                  f"sola intervencion. Continua desde ahi con coherencia: NO "
                  f"saludes, NO digas otra vez que lo haras enseguida ni "
                  f"repitas esa idea con otras palabras. Entra directo al "
                  f"contenido de la respuesta.")
        return s

    def pensar(self, mensaje_usuario: str, preambulo: str | None = None) -> str:
        _sanear_historial(self.historial)   # descarta turnos rotos previos
        self.historial.append({"role": "user", "content": mensaje_usuario})
        modelo = self._modelo_para(mensaje_usuario)

        sistema = self._sistema(preambulo)

        while True:
            respuesta = self.client.messages.create(
                model=modelo,
                max_tokens=1024,
                system=sistema,
                tools=tools.TOOLS,
                messages=self.historial,
            )

            # Si Claude quiere ejecutar un poder:
            if respuesta.stop_reason == "tool_use":
                self.historial.append({"role": "assistant", "content": respuesta.content})
                resultados = _ejecutar_bloques(respuesta.content)
                self.historial.append({"role": "user", "content": resultados})
                continue  # vuelve a preguntarle a Claude que decir tras la accion

            # Respuesta normal de texto:
            texto = "".join(b.text for b in respuesta.content if b.type == "text")
            self.historial.append({"role": "assistant", "content": respuesta.content})
            return texto

    def pensar_en_frases(self, mensaje_usuario: str, preambulo: str | None = None):
        """Igual que pensar(), pero va entregando frases apenas estan listas.

        Permite empezar a hablar mientras Claude sigue escribiendo, en vez de
        esperar la respuesta completa. Devuelve un generador de frases.
        `preambulo` es la muletilla que ya sono, para continuar desde ella.
        """
        _sanear_historial(self.historial)   # descarta turnos rotos previos
        self.historial.append({"role": "user", "content": mensaje_usuario})
        modelo = self._modelo_para(mensaje_usuario)
        sistema = self._sistema(preambulo)

        # El modelo se consume A TODA VELOCIDAD en un hilo aparte y las frases
        # se dejan en una cola. Antes el generador se bloqueaba esperando a que
        # se terminara de REPRODUCIR cada frase, y las herramientas (mostrar
        # imagenes, mapas) no se ejecutaban hasta el final: las imagenes
        # aparecian diez o treinta segundos tarde. Asi salen de inmediato.
        import queue as _q
        import threading as _t
        cola = _q.Queue()
        FIN = object()

        def _worker():
            try:
                while True:
                    with self.client.messages.stream(
                        model=modelo,
                        max_tokens=400,      # respuestas habladas: alcanza
                        system=sistema,
                        tools=tools.TOOLS,
                        messages=self.historial,
                    ) as flujo:
                        buffer = ""
                        primera = True
                        for trozo in flujo.text_stream:
                            buffer += trozo
                            while True:
                                m = FIN_FRASE.search(buffer)
                                minimo = MIN_PRIMERA if primera else MIN_FRASE
                                if not m or m.end() < minimo:
                                    break
                                frase = buffer[:m.start()].strip()
                                buffer = buffer[m.end():]
                                if frase:
                                    primera = False
                                    cola.put(frase)
                        respuesta = flujo.get_final_message()

                    if buffer.strip():
                        cola.put(buffer.strip())

                    self.historial.append({"role": "assistant",
                                           "content": respuesta.content})
                    if respuesta.stop_reason != "tool_use":
                        return
                    # Se ejecutan YA, sin esperar a que termine de hablar
                    resultados = _ejecutar_bloques(respuesta.content)
                    self.historial.append({"role": "user",
                                           "content": resultados})
            except Exception as e:
                cola.put(e)
            finally:
                cola.put(FIN)

        _t.Thread(target=_worker, daemon=True).start()

        while True:
            item = cola.get()
            if item is FIN:
                return
            if isinstance(item, Exception):
                raise item
            yield item
