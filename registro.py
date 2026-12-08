"""
Registro de diagnostico de MARK 3.

Como la aplicacion corre sin consola (pythonw), no hay donde ver los mensajes.
Este modulo los guarda en mark1.log, dentro de la carpeta de Jarvis.
"""
import os
import sys
import time

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mark1.log")
_inicio = time.time()


def _consola_segura():
    """Evita que un caracter raro tumbe la aplicacion.

    La consola de Windows usa cp1252, que no puede representar emojis ni
    flechas. Un print con uno de esos caracteres lanza UnicodeEncodeError y
    corta la ejecucion. Con errors='replace' se dibuja un simbolo y sigue.
    """
    for flujo in (sys.stdout, sys.stderr):
        try:
            if flujo is not None:
                flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_consola_segura()


def limpiar():
    """Empieza un registro nuevo (se llama al arrancar la aplicacion)."""
    global _inicio
    _inicio = time.time()
    try:
        with open(RUTA, "w", encoding="utf-8") as f:
            f.write(f"=== MARK 3 — registro iniciado "
                    f"{time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
    except Exception:
        pass


def log(mensaje):
    """Anota una linea con el segundo transcurrido desde el arranque."""
    try:
        with open(RUTA, "a", encoding="utf-8") as f:
            f.write(f"[{time.time() - _inicio:7.1f}s] {mensaje}\n")
    except Exception:
        pass
