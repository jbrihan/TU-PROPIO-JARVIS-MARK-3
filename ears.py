"""
Los OIDOS de Jarvis (voz -> texto).

Graba del microfono con sounddevice (compatible con Python 3.14, a diferencia
de PyAudio) y transcribe con el reconocimiento de Google (gratis, con internet).

Detecta automaticamente cuando empezas y dejas de hablar (por energia del audio).
"""
import os
import time

import numpy as np
import sounddevice as sd
import speech_recognition as sr

from registro import log

SAMPLE_RATE = 16000      # Hz
BLOCK = 0.1              # segundos por bloque de analisis
SILENCIO_FIN = 0.75      # seg de silencio para dar por terminada la frase
MAX_FRASE = 15           # seg maximo de una frase
ESPERA_INICIO = 8        # seg esperando a que empieces a hablar
UMBRAL_MINIMO = 45       # piso del umbral de voz (bajalo si no te detecta)

# --- Interrumpir a MARK 2 mientras habla ---
# Si usas PARLANTES (o grabas video con el audio al aire), el microfono lo
# escucha a el y puede cortarse solo. Con auriculares funciona perfecto.
# Poner INTERRUPCION_ACTIVA = False para desactivarlo del todo.
INTERRUPCION_ACTIVA = True
INTERRUPCION_FACTOR = 6.0     # cuanto mas fuerte que el ambiente hay que hablar
INTERRUPCION_BLOQUES = 5      # bloques seguidos (0.1s c/u) de voz sostenida
INTERRUPCION_GRACIA = 1.8     # seg iniciales en los que no se puede interrumpir

# Deteccion de doble aplauso (clap-clap): despierta a MARK 1 sin hablar.
PALMADA = "__PALMADA__"  # valor especial que devuelve listen() al detectarla


class Ears:
    def __init__(self, nivel_callback=None):
        """nivel_callback: funcion opcional que recibe el volumen actual (0 a 1).

        La usa la interfaz para que las barras del espectro reaccionen a la voz
        en tiempo real mientras escucha.
        """
        self.recognizer = sr.Recognizer()
        self.nivel_callback = nivel_callback
        self.umbral = self._calibrar()

    def _reportar(self, energia):
        if self.nivel_callback is None:
            return
        try:
            self.nivel_callback(min(1.0, energia / (self.umbral * 5.0)))
        except Exception:
            pass

    def _rms(self, bloque) -> float:
        """Energia (volumen) de un bloque de audio."""
        return float(np.sqrt(np.mean(bloque.astype(np.float64) ** 2)))

    def _calibrar(self) -> float:
        """Mide el ruido de fondo y fija el umbral de deteccion de voz.

        El umbral se calcula relativo al ambiente real del equipo. Un piso fijo
        alto no sirve: en un microfono limpio (ambiente ~12 RMS) la voz normal
        puede quedar muy por debajo y no detectarse nunca.

        Si existe UMBRAL_VOZ en el .env, se usa ese valor y no se calibra.
        """
        fijo = os.getenv("UMBRAL_VOZ", "").strip()
        if fijo:
            try:
                umbral = float(fijo)
                print(f"[Oidos] Umbral fijo del .env: {umbral:.0f}")
                return umbral
            except ValueError:
                pass

        print("[Oidos] Calibrando ruido de fondo... (silencio 1 seg)")
        grabacion = sd.rec(int(1 * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                           channels=1, dtype="int16")
        sd.wait()
        muestras = grabacion[:, 0]
        ruido = self._rms(muestras)

        # El umbral se compara contra el RMS de bloques de 0.1s, asi que el
        # ambiente hay que medirlo EN LA MISMA ESCALA. Usar la amplitud maxima
        # de una muestra suelta inflaba el umbral casi 10 veces.
        tam = int(BLOCK * SAMPLE_RATE)
        bloques = [self._rms(muestras[i:i + tam])
                   for i in range(0, len(muestras) - tam + 1, tam)]
        pico = max(bloques) if bloques else ruido

        umbral = max(ruido * 3.5, pico * 1.6, UMBRAL_MINIMO)
        print(f"[Oidos] Ambiente rms={ruido:.0f} pico={pico:.0f} "
              f"-> umbral {umbral:.0f}")
        try:
            disp = sd.query_devices(kind="input")["name"]
        except Exception:
            disp = "?"
        log(f"MICROFONO: {disp}")
        log(f"CALIBRACION: ambiente rms={ruido:.0f} pico={pico:.0f} "
            f"-> umbral={umbral:.0f}")
        return umbral

    @staticmethod
    def _analizar_palmada(energias: list, umbral: float):
        """Analiza lo grabado buscando un doble aplauso.

        Un aplauso es una rafaga MUY corta (1-2 bloques de 0.1s) y fuerte;
        una palabra dura 3 bloques o mas. Se segmenta con un umbral alto para
        ignorar la cola de eco que deja el golpe en la habitacion.

        Devuelve (es_palmada, detalle) — el detalle va al registro para poder
        diagnosticar aplausos que no se reconocieron.
        """
        alto = max(umbral * 2.0, 250.0)
        pico_req = max(umbral * 3.0, 500.0)

        grupos = []            # [largo_en_bloques, pico] de cada rafaga
        actual = None
        for e in energias:
            if e > alto:
                if actual is None:
                    actual = [0, 0.0]
                actual[0] += 1
                actual[1] = max(actual[1], e)
            elif actual is not None:
                grupos.append(actual)
                actual = None
        if actual is not None:
            grupos.append(actual)

        fuertes = sum(1 for g in grupos if g[1] > pico_req)
        es = (2 <= len(grupos) <= 6
              and all(g[0] <= 2 for g in grupos)
              and fuertes >= 2)
        detalle = (f"rafagas={[(g[0], int(g[1])) for g in grupos]} "
                   f"(se necesitan 2+, de hasta 2 bloques, con pico > "
                   f"{pico_req:.0f})")
        return es, detalle

    def _es_palmada(self, energias: list, umbral: float) -> bool:
        es, _ = self._analizar_palmada(energias, umbral)
        return es

    def vigilar_interrupcion(self, parar, al_detectar,
                             factor=INTERRUPCION_FACTOR,
                             bloques_seguidos=INTERRUPCION_BLOQUES,
                             gracia=INTERRUPCION_GRACIA):
        """Escucha MIENTRAS MARK habla y avisa si el usuario lo interrumpe.

        Con parlantes (o al grabar video) el microfono OYE A MARK 2, y sin
        cuidado se corta a si mismo. Por eso: umbral muy por encima del
        normal, voz sostenida durante medio segundo, y un periodo de gracia
        inicial en el que no se acepta ninguna interrupcion.
        """
        if not INTERRUPCION_ACTIVA:
            return
        umbral = self.umbral * factor
        tam = int(BLOCK * SAMPLE_RATE)
        seguidos = 0
        inicio = time.time()
        try:
            with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                                dtype="int16", blocksize=tam) as stream:
                while not parar.is_set():
                    bloque, _ = stream.read(tam)
                    if time.time() - inicio < gracia:
                        continue          # todavia no se puede interrumpir
                    nivel = self._rms(bloque[:, 0])
                    if nivel > umbral:
                        seguidos += 1
                        if seguidos >= bloques_seguidos:
                            log(f"INTERRUPCION: voz sostenida "
                                f"(nivel {nivel:.0f} > umbral {umbral:.0f})")
                            al_detectar()
                            return
                    else:
                        seguidos = 0
        except Exception as e:
            log(f"vigilancia de interrupcion detenida: {e}")

    def listen(self) -> str | None:
        """Escucha una frase completa y la devuelve como texto (o None).

        Si detecta un doble aplauso devuelve PALMADA en vez de texto.
        """
        print("\n[Oidos] Escuchando...")
        tam_bloque = int(BLOCK * SAMPLE_RATE)
        frames = []
        energias = []       # energia de cada bloque grabado (detecta palmadas)
        hablando = False
        silencio_acum = 0.0
        tiempo_total = 0.0
        pico_maximo = 0.0   # el nivel mas alto oido, para el diagnostico

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                            dtype="int16", blocksize=tam_bloque) as stream:
            while True:
                bloque, _ = stream.read(tam_bloque)
                muestras = bloque[:, 0]
                energia = self._rms(muestras)
                pico_maximo = max(pico_maximo, energia)
                self._reportar(energia)
                tiempo_total += BLOCK

                if energia > self.umbral:
                    hablando = True
                    silencio_acum = 0.0
                    frames.append(muestras.copy())
                    energias.append(energia)
                elif hablando:
                    silencio_acum += BLOCK
                    frames.append(muestras.copy())
                    energias.append(energia)
                    if silencio_acum >= SILENCIO_FIN:
                        break   # termino de hablar

                # Timeouts
                if not hablando and tiempo_total >= ESPERA_INICIO:
                    log(f"ESCUCHA: silencio {ESPERA_INICIO}s — el nivel mas alto "
                        f"fue {pico_maximo:.0f}, hace falta pasar de "
                        f"{self.umbral:.0f}")
                    return None
                if hablando and tiempo_total >= MAX_FRASE:
                    break

        if not frames:
            log(f"ESCUCHA: nada detectado en {ESPERA_INICIO}s "
                f"(pico maximo {pico_maximo:.0f} vs umbral {self.umbral:.0f})")
            return None

        # Antes de mandar a reconocer: fue un doble aplauso?
        es_palmada, detalle = self._analizar_palmada(energias, self.umbral)
        if es_palmada:
            log(f"PALMADA doble detectada — {detalle}")
            return PALMADA
        # Si parecia golpe pero no califico, se anota el porque (diagnostico)
        if len(energias) <= 20 and any(e > self.umbral * 2 for e in energias):
            log(f"posible palmada RECHAZADA — {detalle}")

        audio_np = np.concatenate(frames)
        dur = len(audio_np) / SAMPLE_RATE
        log(f"ESCUCHA: voz detectada, {dur:.1f}s (pico {pico_maximo:.0f})")

        audio_data = sr.AudioData(audio_np.tobytes(), SAMPLE_RATE, 2)  # 2 bytes = int16
        try:
            texto = self.recognizer.recognize_google(audio_data, language="es-ES")
            print(f"TU: {texto}")
            log(f"RECONOCIDO: {texto!r}")
            return texto
        except sr.UnknownValueError:
            log("RECONOCIMIENTO: no se entendio el audio")
            return None
        except sr.RequestError as e:
            print(f"[Oidos] Error de conexion: {e}")
            log(f"RECONOCIMIENTO: error de conexion: {e}")
            return None
