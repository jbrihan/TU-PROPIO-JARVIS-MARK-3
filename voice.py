"""
La VOZ de Jarvis (texto -> voz).

Usa SAPI de Windows directamente (via pywin32). Es mucho mas estable que
pyttsx3, que tiene un bug conocido: solo suena la primera vez y despues
se queda mudo aunque el programa siga funcionando.

Proveedores de voz soportados (elige el primero que este configurado):
  1. Fish Audio   -> FISH_AUDIO_API_KEY  + FISH_AUDIO_VOICE_ID
  2. ElevenLabs   -> ELEVENLABS_API_KEY  + ELEVENLABS_VOICE_ID
  3. Windows SAPI -> por defecto, gratis y sin conexion
"""
import os
import threading
import time

# Preferencias de voz: primero masculina en espanol, luego cualquiera en espanol.
PREFERIDAS = ("pablo", "raul", "jorge", "diego", "male")
IDIOMA_PREFERIDO = "spanish"

# --- Anti-corte de auriculares inalambricos ---
# Los auriculares bluetooth/wireless apagan el amplificador cuando no hay audio
# y tardan ~0.3s en despertar, comiendose el inicio de cada frase.
# Solucion: mantener abierto un flujo de audio con silencio inaudible para que
# el dispositivo nunca se duerma.
MANTENER_AUDIO_DESPIERTO = True
NIVEL_SILENCIO = 0.0002   # inaudible; subilo a 0.001 si tu auricular igual se duerme


class Voice:
    def __init__(self):
        self.eleven_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
        self.eleven_voice = os.getenv("ELEVENLABS_VOICE_ID", "").strip()

        self.fish_key = os.getenv("FISH_AUDIO_API_KEY", "").strip()
        self.fish_voice = os.getenv("FISH_AUDIO_VOICE_ID", "").strip()

        if self.fish_key and self.fish_voice:
            self.mode = "fish"
            self._n = 0
            print("[Voz] Usando: Fish Audio")
        elif self.eleven_key and self.eleven_voice:
            self.mode = "elevenlabs"
            self._init_elevenlabs()
            print("[Voz] Usando: ElevenLabs (voz realista)")
        else:
            self.mode = "windows"
            self._init_windows()

        # Se activa cuando el usuario interrumpe hablando: corta el audio.
        self.detener_flag = threading.Event()

        self._keepalive = None
        if MANTENER_AUDIO_DESPIERTO:
            self._mantener_despierto()

    # ---------- Evita que el auricular se duerma ----------
    def _mantener_despierto(self):
        """Abre un flujo de salida con silencio inaudible y lo deja corriendo.

        Asi el auricular inalambrico no apaga su amplificador entre frases y
        no se pierde el comienzo de cada respuesta.
        """
        try:
            import numpy as np
            import sounddevice as sd

            def callback(salida, frames, tiempo, estado):
                # Ruido minimo (no silencio absoluto): algunos auriculares
                # detectan la ausencia total de senal y se duermen igual.
                salida[:] = (np.random.random_sample(salida.shape).astype("float32")
                             - 0.5) * NIVEL_SILENCIO

            self._keepalive = sd.OutputStream(samplerate=44100, channels=2,
                                              dtype="float32", blocksize=1024,
                                              callback=callback)
            self._keepalive.start()
            print("[Voz] Anti-corte activado (el auricular no se dormira)")
        except Exception as e:
            print(f"[Voz] No pude activar el anti-corte: {e}")
            self._keepalive = None

    def cerrar(self):
        """Libera el flujo de audio de fondo."""
        if self._keepalive is not None:
            try:
                self._keepalive.stop()
                self._keepalive.close()
            except Exception:
                pass
            self._keepalive = None

    # ---------- Voz de Windows (SAPI directo) ----------
    def _init_windows(self):
        import win32com.client
        self.speaker = win32com.client.Dispatch("SAPI.SpVoice")

        voces = list(self.speaker.GetVoices())
        elegida = None

        # 1) Voz masculina en espanol, si existe
        for v in voces:
            d = v.GetDescription().lower()
            if IDIOMA_PREFERIDO in d and any(p in d for p in PREFERIDAS):
                elegida = v
                break
        # 2) Cualquier voz en espanol (pronuncia bien)
        if elegida is None:
            for v in voces:
                if IDIOMA_PREFERIDO in v.GetDescription().lower():
                    elegida = v
                    break
        # 3) La primera disponible
        if elegida is None and voces:
            elegida = voces[0]

        if elegida is not None:
            self.speaker.Voice = elegida
            print(f"[Voz] Usando: {elegida.GetDescription()}")

        self.speaker.Rate = 1      # velocidad: -10 (lento) a 10 (rapido)
        self.speaker.Volume = 100  # 0 a 100

    # ---------- Voz realista de ElevenLabs ----------
    def _init_elevenlabs(self):
        from elevenlabs.client import ElevenLabs
        self.client = ElevenLabs(api_key=self.eleven_key)
        self._n = 0   # contador para no pisar el archivo mientras suena

    def _reproducir_mp3(self, ruta):
        """Reproduce un MP3 con el reproductor nativo de Windows (MCI).

        Se reproduce SIN bloquear y se vigila en un bucle, para poder cortarlo
        a mitad si el usuario interrumpe hablando. (Evita pygame, que no tiene
        version compatible con Python 3.14.)
        """
        import ctypes
        self._n = (self._n + 1) % 1000
        alias = f"mark1_{self._n}"   # alias unico: si se reusa, MCI reproduce
                                     # el audio anterior en vez del nuevo
        mci = ctypes.windll.winmm.mciSendStringW
        mci(f'open "{ruta}" type mpegvideo alias {alias}', None, 0, None)
        mci(f"play {alias}", None, 0, None)

        estado = ctypes.create_unicode_buffer(64)
        while True:
            if self.detener_flag.is_set():
                mci(f"stop {alias}", None, 0, None)
                break
            mci(f"status {alias} mode", estado, 64, None)
            if estado.value != "playing":
                break
            time.sleep(0.04)
        mci(f"close {alias}", None, 0, None)

    # ---------- interrupcion ----------
    def detener(self):
        """Corta lo que se este diciendo ahora mismo."""
        self.detener_flag.set()

    def reanudar(self):
        """Limpia la marca de interrupcion antes de volver a hablar."""
        self.detener_flag.clear()

    @property
    def interrumpido(self) -> bool:
        return self.detener_flag.is_set()

    # ---------- Cache de audio ----------
    def _ruta_cache(self, text: str):
        """Devuelve la ruta del mp3 cacheado para este texto y esta voz.

        Frases fijas como el saludo de arranque se generan una sola vez, en
        vez de pedirlas por internet en cada inicio (ahorra varios segundos).
        """
        import hashlib
        carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "cache_voz")
        os.makedirs(carpeta, exist_ok=True)
        clave = f"{self.mode}|{getattr(self, 'fish_voice', '')}|" \
                f"{getattr(self, 'eleven_voice', '')}|{text}"
        h = hashlib.md5(clave.encode("utf-8")).hexdigest()[:20]
        return os.path.join(carpeta, f"{h}.mp3")

    # ---------- Voz de Fish Audio ----------
    def _decir_fish(self, text: str):
        """Pide el audio a Fish Audio y lo reproduce (usando cache)."""
        self._reproducir_mp3(self._generar_fish(text))

    def _generar_fish(self, text: str) -> str:
        """Genera el mp3 y devuelve su ruta, sin reproducirlo."""
        ruta = self._ruta_cache(text)
        if os.path.exists(ruta) and os.path.getsize(ruta) > 0:
            return ruta

        # Numeros, precios y direcciones web se escriben como se DICEN.
        import hablar
        text = hablar.normalizar(text)

        import requests
        r = requests.post(
            "https://api.fish.audio/v1/tts",
            headers={
                "Authorization": f"Bearer {self.fish_key}",
                "Content-Type": "application/json",
            },
            json={
                "text": text,
                "reference_id": self.fish_voice,
                "format": "mp3",
                "latency": "balanced",   # ~25% mas rapido que "normal"
            },
            timeout=60,
        )
        if r.status_code != 200:
            raise RuntimeError(f"Fish Audio respondio {r.status_code}: {r.text[:200]}")

        with open(ruta, "wb") as f:
            f.write(r.content)
        return ruta

    def say(self, text: str):
        print(f"JARVIS: {text}")
        if not text or not text.strip():
            return

        try:
            if self.mode == "windows":
                import hablar
                self.speaker.Speak(hablar.normalizar(text))   # sincrono
            elif self.mode == "fish":
                self._decir_fish(text)
            else:
                ruta = self._ruta_cache(text)
                if not (os.path.exists(ruta) and os.path.getsize(ruta) > 0):
                    audio = self.client.text_to_speech.convert(
                        voice_id=self.eleven_voice,
                        model_id="eleven_multilingual_v2",
                        text=text,
                    )
                    with open(ruta, "wb") as f:
                        for chunk in audio:
                            f.write(chunk)
                self._reproducir_mp3(ruta)
        except Exception as e:
            print(f"[Voz] No pude reproducir el audio: {e}")

    def pregenerar(self, texto: str):
        """Genera y cachea el audio de una frase sin reproducirla.

        Se usa al arrancar para dejar listas las muletillas ('Enseguida,
        senor') y que suenen al instante cuando hagan falta.
        """
        try:
            if self.mode == "fish":
                self._generar_fish(texto)
        except Exception:
            pass

    def decir_frases(self, frases, al_empezar=None):
        """Habla una secuencia de frases encadenando generacion y reproduccion.

        Mientras suena una frase, ya se esta generando la siguiente. Asi el
        usuario empieza a escuchar despues de la primera frase en vez de
        esperar a que se genere la respuesta entera.

        `frases` puede ser un generador (por ejemplo el del cerebro en
        streaming). `al_empezar` se llama con el texto de cada frase justo
        antes de reproducirla.
        """
        import threading

        if self.mode == "windows":
            # SAPI ya es local e instantaneo: no hace falta encadenar.
            completo = []
            for f in frases:
                completo.append(f)
                if al_empezar:
                    al_empezar(f)
                self.say(f)
            return " ".join(completo)

        completo = []
        siguiente = {}

        def generar(texto):
            try:
                siguiente["ruta"] = self._generar_fish(texto)
            except Exception as e:
                siguiente["error"] = e

        pendiente = None      # (texto, hilo)
        for frase in frases:
            if self.detener_flag.is_set():
                break         # el usuario interrumpio: no seguimos hablando
            if pendiente is None:
                h = threading.Thread(target=generar, args=(frase,))
                h.start()
                pendiente = (frase, h)
                continue

            # Espera el audio anterior, lo reproduce y de paso arranca este
            texto_ant, hilo_ant = pendiente
            hilo_ant.join()
            ruta = siguiente.pop("ruta", None)
            err = siguiente.pop("error", None)

            h = threading.Thread(target=generar, args=(frase,))
            h.start()
            pendiente = (frase, h)

            completo.append(texto_ant)
            if al_empezar:
                al_empezar(texto_ant)
            print(f"JARVIS: {texto_ant}")
            if ruta:
                self._reproducir_mp3(ruta)
            elif err:
                print(f"[Voz] {err}")

        # Ultima frase pendiente
        if pendiente is not None and not self.detener_flag.is_set():
            texto_ant, hilo_ant = pendiente
            hilo_ant.join()
            ruta = siguiente.pop("ruta", None)
            completo.append(texto_ant)
            if al_empezar:
                al_empezar(texto_ant)
            print(f"JARVIS: {texto_ant}")
            if ruta:
                self._reproducir_mp3(ruta)

        return " ".join(completo)
