"""
MEMORIA PERMANENTE de MARK 3.

Guarda datos del usuario en memoria.json (nombre, proyectos, gustos, metas).
Sobrevive a los reinicios: lo que aprende hoy lo recuerda manana.

El cerebro decide QUE guardar usando la herramienta 'recordar', y todo lo
guardado se le inyecta en su contexto en cada conversacion.
"""
import json
import os
import time

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria.json")
MAX_DATOS = 120     # tope para que el contexto no crezca sin limite


def cargar() -> list:
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _escribir(datos: list):
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def guardar_dato(dato: str) -> str:
    """Anota un dato nuevo (evitando duplicados exactos)."""
    dato = (dato or "").strip()
    if not dato:
        return "No habia nada que anotar."
    datos = cargar()
    if any(d["texto"].lower() == dato.lower() for d in datos):
        return "Eso ya lo tenia anotado, senor."
    datos.append({"texto": dato, "fecha": time.strftime("%Y-%m-%d")})
    _escribir(datos[-MAX_DATOS:])
    return f"Anotado en memoria: {dato}"


def olvidar_dato(busqueda: str) -> str:
    """Borra los datos que contengan el texto buscado."""
    busqueda = (busqueda or "").strip().lower()
    if not busqueda:
        return "Digame que debo olvidar."
    datos = cargar()
    quedan = [d for d in datos if busqueda not in d["texto"].lower()]
    n = len(datos) - len(quedan)
    if n == 0:
        return "No encontre nada que coincida en mi memoria."
    _escribir(quedan)
    return f"Olvidado: {n} dato(s) que mencionaban '{busqueda}'."


def resumen() -> str | None:
    """Devuelve la memoria formateada para el contexto del cerebro."""
    datos = cargar()
    if not datos:
        return None
    return "\n".join(f"- {d['texto']} (anotado el {d['fecha']})"
                     for d in datos[-MAX_DATOS:])
