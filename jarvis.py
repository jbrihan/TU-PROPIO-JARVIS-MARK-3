"""
JARVIS - Asistente personal por voz.

Une los oidos (ears), el cerebro (brain) y la voz (voice) en un solo bucle.

MODOS DE ACTIVACION (configurables abajo):
  - Con palabra clave: decis "Jarvis, ..." para despertarlo.
  - Modo conversacion: tras responderte, sigue escuchando SIN que repitas
    "Jarvis" durante unos segundos. Asi charlas natural.
  - Siempre activo: pone REQUIERE_ACTIVACION = False y responde a todo.

Ejecutar:  doble clic en "INICIAR JARVIS.bat"  (o: python jarvis.py)
"""
import os
import re
import time
import difflib
import unicodedata
from dotenv import load_dotenv
load_dotenv()  # carga las claves del archivo .env
import config  # noqa: F401  (carga las claves pegadas en los .txt)

from ears import Ears
from voice import Voice

# ------------------- CONFIGURACION -------------------

# Poner en False para que Jarvis responda SIEMPRE, sin decir su nombre.
REQUIERE_ACTIVACION = True

# Tras responderte, sigue escuchando sin necesidad de decir "Jarvis"
# durante estos segundos. Poner 0 para desactivar.
MODO_CONVERSACION_SEG = 45

# Como el reconocimiento de voz confunde la "J", aceptamos variantes.
VARIANTES_ACTIVACION = (
    "jarvis", "yarvis", "harvis", "charvis", "sharvis", "jarbis", "yarbis",
    "jervis", "yervis", "garvis", "darvis", "travis", "javis", "yavis",
    "jarvi", "yarvi", "arvis", "harbis", "chavis", "jarvys", "jarves",
    "yarves", "marvis", "narvis", "barbis", "salvis", "gervis", "guervis",
    "yerbis", "jerbis", "yarbi", "llarvis", "llavis", "sarvis", "zarvis",
)
PARECIDO_MINIMO = 0.72   # 0 a 1. Bajalo si aun no te reconoce; subilo si se activa solo.

# Frases de activacion de dos palabras ("Mark tres"). Van aparte porque hay que
# buscarlas en la frase completa, no palabra por palabra.
FRASES_ACTIVACION = (
    "mark tres", "mark 3", "mark three", "marc tres", "marktres",
    "mark uno", "mark 1", "marc uno", "mark one", "marcuno", "markuno",
    "mar uno", "marca uno", "march uno", "mark unos", "marcos uno",
)

DESPEDIDAS = ("adios", "adiós", "apagate", "apágate", "hasta luego", "chau", "apaga te")

# -----------------------------------------------------


def _fonetico(palabra: str) -> str:
    """Reduce una palabra a su 'esqueleto sonoro' en espanol.

    El reconocimiento de voz escribe lo que suena, y en espanol varias letras
    suenan igual: j/y/ll/g, b/v, s/z/c. Asi "yarbiss" y "gervis" terminan
    siendo lo mismo que "jarvis", sin necesidad de listar cada variante.
    """
    p = unicodedata.normalize("NFD", palabra.lower())
    p = "".join(c for c in p if unicodedata.category(c) != "Mn")   # sin tildes
    p = p.replace("ll", "j").replace("y", "j").replace("h", "")
    p = re.sub(r"g(?=[ei])", "j", p)      # "ge/gi" suenan como "je/ji"
    p = p.replace("b", "v").replace("z", "s")
    p = re.sub(r"c(?=[ei])", "s", p)
    p = re.sub(r"(.)\1+", r"\1", p)       # colapsa letras repetidas
    return p


_JARVIS_FON = _fonetico("jarvis")


def detectar_activacion(texto: str):
    """Busca la palabra 'Jarvis' (o parecidas) en la frase.

    Devuelve (True, resto_del_pedido) si la encuentra, si no (False, None).
    """
    bajo = texto.lower()

    # 1) Frases de dos palabras: "mark uno", "mark 1"...
    for frase in FRASES_ACTIVACION:
        i = bajo.find(frase)
        if i >= 0:
            resto = (texto[:i] + texto[i + len(frase):]).strip(" ,.;:")
            return True, resto

    # 2) Palabra suelta: "jarvis" y sus variantes mal escuchadas
    palabras = texto.split()
    for i, palabra in enumerate(palabras):
        limpia = palabra.strip(" ,.;:!?¿¡").lower()
        if not limpia:
            continue
        # Coincidencia exacta con alguna variante conocida
        if limpia in VARIANTES_ACTIVACION:
            resto = " ".join(palabras[:i] + palabras[i + 1:])
            return True, resto.strip(" ,.")
        # Coincidencia por sonido: compara los esqueletos foneticos
        fon = _fonetico(limpia)
        if fon == _JARVIS_FON:
            resto = " ".join(palabras[:i] + palabras[i + 1:])
            return True, resto.strip(" ,.")
        if difflib.SequenceMatcher(None, fon, _JARVIS_FON).ratio() >= PARECIDO_MINIMO:
            resto = " ".join(palabras[:i] + palabras[i + 1:])
            return True, resto.strip(" ,.")
    return False, None


def crear_cerebro():
    """Usa el cerebro inteligente (IA) si hay clave; si no, el modo basico."""
    if os.getenv("ANTHROPIC_API_KEY", "").strip():
        from brain import Brain
        print("[Cerebro] Modo INTELIGENTE (IA de Claude)")
        return Brain(), "inteligente"
    else:
        from brain_local import LocalBrain
        print("[Cerebro] Modo BASICO (sin IA, sin clave)")
        return LocalBrain(), "basico"


def main():
    voz = Voice()
    cerebro, modo = crear_cerebro()
    oidos = Ears()

    if not REQUIERE_ACTIVACION:
        print("[Modo] SIEMPRE ACTIVO - no hace falta decir 'Jarvis'")
    else:
        print(f"[Modo] Palabra clave 'Jarvis' + conversacion de {MODO_CONVERSACION_SEG}s")

    if modo == "inteligente":
        voz.say("Sistemas en linea. A sus ordenes, senor.")
    else:
        voz.say("Sistemas en linea, en modo basico. A sus ordenes, senor.")

    conversacion_hasta = 0.0   # hasta que momento sigue escuchando sin palabra clave

    while True:
        texto = oidos.listen()
        if not texto:
            continue

        texto_min = texto.lower()

        # Despedida -> apagar
        if any(d in texto_min for d in DESPEDIDAS):
            voz.say("Hasta pronto, senor.")
            break

        # ¿Debe responder?
        en_conversacion = time.time() < conversacion_hasta

        if not REQUIERE_ACTIVACION:
            pedido = texto.strip()
        elif en_conversacion:
            # Ya estamos charlando: no hace falta repetir "Jarvis"
            # (pero si lo dice igual, se lo quitamos)
            activado, resto = detectar_activacion(texto)
            pedido = resto if activado else texto.strip()
            print("   [en conversacion - no hace falta decir Jarvis]")
        else:
            activado, resto = detectar_activacion(texto)
            if not activado:
                print("   (ignorado: falta decir 'Jarvis')")
                continue
            pedido = resto

        if not pedido:
            voz.say("Si, senor?")
            conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
            continue

        try:
            respuesta = cerebro.pensar(pedido)
            voz.say(respuesta)
            # Abre/renueva la ventana de conversacion natural
            conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
        except Exception as e:
            print(f"[Error] {e}")
            voz.say("Disculpe senor, tuve un problema al procesar eso.")


if __name__ == "__main__":
    main()
