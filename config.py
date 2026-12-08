"""
DATOS PERSONALES de quien usa Jarvis.

No se escriben en el codigo: se leen del archivo .env (que no se sube a GitHub).
Las claves tambien se pueden pegar en los .txt de "PEGA AQUI TUS CLAVES".
"""
import os

from dotenv import load_dotenv

load_dotenv()

CARPETA_CLAVES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "PEGA AQUI TUS CLAVES")
_NOMBRES = {
    "CLAVE_CLAUDE": "ANTHROPIC_API_KEY",
    "CLAVE_FISH": "FISH_AUDIO_API_KEY",
    "ID_DE_LA_VOZ": "FISH_AUDIO_VOICE_ID",
    "NOMBRE": "NOMBRE_USUARIO",
    "CIUDAD": "CIUDAD",
    "PAIS": "PAIS",
}


def _cargar_claves():
    """Lee los .txt de claves. Si el .env ya tiene un valor, ese manda."""
    if not os.path.isdir(CARPETA_CLAVES):
        return
    for archivo in os.listdir(CARPETA_CLAVES):
        if not archivo.lower().endswith(".txt"):
            continue
        # utf-8-sig: el Bloc de notas puede agregar una marca al inicio
        with open(os.path.join(CARPETA_CLAVES, archivo),
                  encoding="utf-8-sig", errors="ignore") as f:
            for linea in f:
                linea = linea.strip()
                if linea.startswith("sk-ant-"):      # pego la clave sola
                    linea = "CLAVE_CLAUDE=" + linea
                nombre, _, valor = linea.partition("=")
                variable = _NOMBRES.get(nombre.strip())
                valor = valor.strip().strip("\"'")
                if variable and valor and not os.environ.get(variable):
                    os.environ[variable] = valor


_cargar_claves()

NOMBRE_USUARIO = os.getenv("NOMBRE_USUARIO", "").strip()
CIUDAD = os.getenv("CIUDAD", "").strip() or "Lima"
PAIS = os.getenv("PAIS", "").strip() or "Peru"
