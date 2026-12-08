"""
DATOS PERSONALES de quien usa Jarvis.

No se escriben en el codigo: se leen del archivo .env (que no se sube a GitHub).
"""
import os

from dotenv import load_dotenv

load_dotenv()

NOMBRE_USUARIO = os.getenv("NOMBRE_USUARIO", "").strip()
CIUDAD = os.getenv("CIUDAD", "").strip() or "Lima"
PAIS = os.getenv("PAIS", "").strip() or "Peru"
