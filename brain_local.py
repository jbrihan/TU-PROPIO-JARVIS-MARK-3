"""
CEREBRO BASICO de Jarvis (sin IA, sin clave, gratis).

No charla libremente, pero reconoce comandos fijos y ejecuta los poderes.
Ideal para probar Jarvis sin necesidad de la clave de Anthropic.

Cuando pongas tu clave en el .env, jarvis.py usa automaticamente el cerebro
inteligente (brain.py) en su lugar.
"""
import re
import random
import tools


class LocalBrain:
    def pensar(self, texto: str) -> str:
        t = texto.lower().strip()

        # --- Hora / fecha ---
        if "hora" in t or "fecha" in t or "dia es" in t or "día es" in t:
            return tools.obtener_hora()

        # --- Clima ---
        if "clima" in t or "tiempo" in t or "temperatura" in t:
            m = re.search(r"en ([a-záéíóúñ ]+)", t)
            return tools.obtener_clima(m.group(1).strip() if m else "")

        # --- Musica / multimedia ---
        if "pausa" in t or "pausá" in t or "para la música" in t:
            return tools.control_multimedia("pausa")
        if "reproduce" in t or "play" in t or "dale play" in t:
            return tools.control_multimedia("play")
        if "siguiente" in t or "próxima" in t or "proxima" in t:
            return tools.control_multimedia("siguiente")
        if "anterior" in t:
            return tools.control_multimedia("anterior")
        if "sube" in t and "volumen" in t or "subí el volumen" in t:
            return tools.control_multimedia("subir volumen")
        if "baja" in t and "volumen" in t or "bajá el volumen" in t:
            return tools.control_multimedia("bajar volumen")
        if "silencia" in t or "mutea" in t:
            return tools.control_multimedia("silenciar")

        # --- Buscar en internet ---
        m = re.search(r"(?:busca|buscá|búscame|buscar)\s+(.+)", t)
        if m:
            return tools.buscar_en_internet(m.group(1).strip())

        # --- Abrir programas ---
        m = re.search(r"(?:abr[ií]|abre|abrir|inicia|ejecuta)\s+(?:el |la |los |las )?(.+)", t)
        if m:
            return tools.abrir_programa(m.group(1).strip())

        # --- Saludos ---
        if any(s in t for s in ("hola", "buenas", "buenos días", "buen día")):
            return "Hola, señor. ¿En qué puedo ayudarle?"
        if "gracias" in t:
            return "A su servicio, señor."
        if "quién eres" in t or "quien eres" in t or "cómo te llamas" in t:
            return "Soy Jarvis, su asistente personal. Estoy en modo básico por ahora."

        # --- No entendio ---
        opciones = [
            "Disculpe señor, en modo básico solo entiendo comandos como la hora, "
            "el clima, abrir programas, buscar en internet o controlar la música.",
            "No estoy seguro de eso en modo básico, señor. Pruebe con 'qué hora es' "
            "o 'abrí la calculadora'.",
        ]
        return random.choice(opciones)
