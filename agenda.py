"""
AGENDA Y HABITOS de MARK 3.

Tareas con fecha/hora, habitos diarios con racha, y recordatorios hablados.
Todo se guarda en agenda.json (local, sobrevive a los reinicios).

El cerebro la maneja con herramientas: agendar, ver, completar, eliminar,
crear habitos y marcarlos. El bucle principal anuncia por voz lo que vence.
"""
import datetime
import json
import os

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agenda.json")


# ----------------- almacenamiento -----------------

def _cargar() -> dict:
    try:
        with open(RUTA, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("tareas", [])
    d.setdefault("habitos", [])
    return d


def _guardar(d: dict):
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def _hoy() -> str:
    return datetime.date.today().isoformat()


# ----------------- tareas -----------------

def agendar_tarea(texto: str, fecha: str = "", hora: str = "") -> str:
    """Crea una tarea. fecha YYYY-MM-DD y hora HH:MM son opcionales."""
    texto = (texto or "").strip()
    if not texto:
        return "No habia tarea que agendar."
    d = _cargar()
    d["tareas"].append({
        "texto": texto, "fecha": (fecha or "").strip(),
        "hora": (hora or "").strip(), "hecha": False,
        "avisada": False, "creada": _hoy(),
    })
    _guardar(d)
    cuando = " para " + fecha if fecha else ""
    cuando += " a las " + hora if hora else ""
    return f"Agendado{cuando}: {texto}"


def ver_agenda(filtro: str = "hoy") -> str:
    """Lista tareas. filtro: hoy | manana | semana | todo | pendientes."""
    d = _cargar()
    hoy = datetime.date.today()
    filtro = (filtro or "hoy").strip().lower()

    def entra(t):
        if t["hecha"]:
            return False
        if filtro in ("todo", "pendientes") or not t["fecha"]:
            # sin fecha: aparece en 'hoy' y en 'todo'
            return filtro in ("todo", "pendientes", "hoy")
        try:
            f = datetime.date.fromisoformat(t["fecha"])
        except ValueError:
            return filtro in ("todo", "pendientes")
        if filtro == "hoy":
            return f <= hoy                       # incluye atrasadas
        if filtro in ("manana", "mañana"):
            return f == hoy + datetime.timedelta(days=1)
        if filtro == "semana":
            return hoy <= f <= hoy + datetime.timedelta(days=7)
        return True

    tareas = [t for t in d["tareas"] if entra(t)]
    lineas = []
    for t in sorted(tareas, key=lambda x: (x["fecha"] or "9999", x["hora"] or "99")):
        detalle = ""
        if t["fecha"]:
            detalle += " el " + t["fecha"]
        if t["hora"]:
            detalle += " a las " + t["hora"]
        lineas.append(f"- {t['texto']}{detalle}")

    # Habitos de hoy (solo en la vista de hoy)
    if filtro == "hoy" and d["habitos"]:
        for h in d["habitos"]:
            hecho = _hoy() in h["dias_hechos"]
            marca = "ya cumplido hoy" if hecho else "pendiente hoy"
            hora = f" ({h['hora']})" if h.get("hora") else ""
            lineas.append(f"- Habito: {h['texto']}{hora} [{marca}]")

    if not lineas:
        return "No hay nada pendiente en ese periodo."
    return "\n".join(lineas)


def _buscar_tarea(d: dict, busqueda: str):
    b = (busqueda or "").strip().lower()
    for t in d["tareas"]:
        if not t["hecha"] and b and b in t["texto"].lower():
            return t
    return None


def completar_tarea(busqueda: str) -> str:
    d = _cargar()
    t = _buscar_tarea(d, busqueda)
    if not t:
        return "No encontre esa tarea pendiente."
    t["hecha"] = True
    _guardar(d)
    return f"Tarea completada: {t['texto']}"


def eliminar_tarea(busqueda: str) -> str:
    d = _cargar()
    t = _buscar_tarea(d, busqueda)
    if not t:
        return "No encontre esa tarea pendiente."
    d["tareas"].remove(t)
    _guardar(d)
    return f"Tarea eliminada: {t['texto']}"


# ----------------- habitos -----------------

def crear_habito(texto: str, hora: str = "") -> str:
    """Crea un habito diario. hora HH:MM opcional (para el recordatorio)."""
    texto = (texto or "").strip()
    if not texto:
        return "No habia habito que crear."
    d = _cargar()
    if any(texto.lower() == h["texto"].lower() for h in d["habitos"]):
        return "Ese habito ya existe."
    d["habitos"].append({"texto": texto, "hora": (hora or "").strip(),
                         "dias_hechos": [], "avisado": ""})
    _guardar(d)
    return f"Habito creado: {texto}" + (f" (recordatorio a las {hora})" if hora else "")


def _racha(dias: list) -> int:
    """Dias consecutivos cumplidos contando hacia atras desde hoy."""
    racha, dia = 0, datetime.date.today()
    hechos = set(dias)
    while dia.isoformat() in hechos:
        racha += 1
        dia -= datetime.timedelta(days=1)
    return racha


def marcar_habito(busqueda: str) -> str:
    d = _cargar()
    b = (busqueda or "").strip().lower()
    for h in d["habitos"]:
        if b and b in h["texto"].lower():
            if _hoy() in h["dias_hechos"]:
                return f"Ya habia cumplido '{h['texto']}' hoy. Racha: {_racha(h['dias_hechos'])} dias."
            h["dias_hechos"].append(_hoy())
            _guardar(d)
            r = _racha(h["dias_hechos"])
            return f"Cumplido: {h['texto']}. Racha actual: {r} dia(s) seguido(s)."
    return "No encontre ese habito."


def eliminar_habito(busqueda: str) -> str:
    d = _cargar()
    b = (busqueda or "").strip().lower()
    for h in d["habitos"]:
        if b and b in h["texto"].lower():
            d["habitos"].remove(h)
            _guardar(d)
            return f"Habito eliminado: {h['texto']}"
    return "No encontre ese habito."


# ----------------- recordatorios y contexto -----------------

def recordatorios_pendientes() -> list:
    """Avisos que ya vencieron y no se anunciaron. Los marca como avisados."""
    d = _cargar()
    ahora = datetime.datetime.now()
    hhmm = ahora.strftime("%H:%M")
    avisos = []
    cambio = False

    for t in d["tareas"]:
        if t["hecha"] or t.get("avisada") or not t["hora"]:
            continue
        fecha = t["fecha"] or _hoy()
        if fecha == _hoy() and t["hora"] <= hhmm:
            avisos.append(f"Senor, le recuerdo: {t['texto']}, "
                          f"programado para las {t['hora']}.")
            t["avisada"] = True
            cambio = True

    for h in d["habitos"]:
        if not h.get("hora") or _hoy() in h["dias_hechos"]:
            continue
        if h.get("avisado") == _hoy():
            continue
        if h["hora"] <= hhmm:
            avisos.append(f"Senor, es hora de su habito: {h['texto']}.")
            h["avisado"] = _hoy()
            cambio = True

    if cambio:
        _guardar(d)
    return avisos


def resumen_hoy() -> str | None:
    """Resumen para el contexto del cerebro (agenda de hoy + habitos)."""
    texto = ver_agenda("hoy")
    if texto.startswith("No hay nada"):
        return None
    return texto
