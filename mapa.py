"""
MAPAS DE RELIEVE 3D para MARK 2.

Busca un lugar, descarga su elevacion real y su mapa, y devuelve todo listo
para que la interfaz lo dibuje en tres dimensiones.

Fuentes, todas gratis y sin clave:
  - Nominatim (OpenStreetMap)  -> coordenadas del lugar
  - AWS Terrarium              -> elevacion real codificada en el color
  - OpenStreetMap              -> textura del mapa

Las imagenes se descargan aca y se mandan como datos incrustados: si el
navegador las pidiera directo, WebGL no podria leerlas por seguridad (CORS).
"""
import base64
import concurrent.futures as cf
import math

import requests

CAB = {"User-Agent": "MARK2-asistente/1.0 (proyecto personal)"}
ZOOM = 10          # 10 = una region amplia con relieve bien visible
LADO = 2           # bloque de 2x2 tiles


def _tile_xy(lat: float, lon: float, z: int):
    """Convierte coordenadas a numero de tile (proyeccion Web Mercator)."""
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    la = math.radians(lat)
    y = (1.0 - math.log(math.tan(la) + 1.0 / math.cos(la)) / math.pi) / 2.0 * n
    return x, y


def buscar_lugar(nombre: str):
    """Devuelve {nombre, lat, lon} o None."""
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search",
                         params={"q": nombre, "format": "json", "limit": 1},
                         headers=CAB, timeout=12).json()
        if not r:
            return None
        d = r[0]
        return {"nombre": d.get("display_name", nombre).split(",")[0],
                "completo": d.get("display_name", nombre),
                "lat": float(d["lat"]), "lon": float(d["lon"])}
    except Exception:
        return None


def _bajar(url: str):
    try:
        r = requests.get(url, headers=CAB, timeout=15)
        if r.status_code == 200 and r.content:
            return "data:image/png;base64," + base64.b64encode(r.content).decode()
    except Exception:
        pass
    return None


def _bloque(x0: int, y0: int, plantilla: str):
    """Descarga un bloque LADOxLADO de tiles, en paralelo."""
    coords = [(i, j) for j in range(LADO) for i in range(LADO)]
    urls = [plantilla.format(z=ZOOM, x=x0 + i, y=y0 + j) for i, j in coords]
    with cf.ThreadPoolExecutor(max_workers=len(urls)) as ex:
        datos = list(ex.map(_bajar, urls))
    return [{"i": i, "j": j, "img": d}
            for (i, j), d in zip(coords, datos) if d]


def preparar_mapa(nombre: str):
    """Reune todo lo necesario para dibujar el lugar en 3D."""
    lugar = buscar_lugar(nombre)
    if not lugar:
        return None

    fx, fy = _tile_xy(lugar["lat"], lugar["lon"], ZOOM)
    # El punto queda centrado dentro del bloque de 2x2
    x0, y0 = int(fx) - LADO // 2, int(fy) - LADO // 2

    with cf.ThreadPoolExecutor(max_workers=2) as ex:
        f_elev = ex.submit(
            _bloque, x0, y0,
            "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png")
        f_mapa = ex.submit(
            _bloque, x0, y0,
            "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
        elevacion, textura = f_elev.result(), f_mapa.result()

    if not elevacion:
        return None

    return {
        "nombre": lugar["nombre"].upper(),
        "completo": lugar["completo"],
        "lat": round(lugar["lat"], 4), "lon": round(lugar["lon"], 4),
        "lado": LADO,
        # posicion del lugar dentro del bloque, de 0 a 1
        "px": (fx - x0) / LADO, "py": (fy - y0) / LADO,
        "elevacion": elevacion, "textura": textura,
    }


def marcadores_cerca(lat: float, lon: float, limite: int = 5):
    """Ciudades y pueblos alrededor, para que floten sobre el relieve.

    Se consulta Overpass, que sí entiende 'lugares poblados cerca de aqui'.
    (Nominatim con un recuadro devolvia resultados irrelevantes.)
    """
    consulta = (f"[out:json][timeout:20];"
                f"(node[place~'^(city|town)$'](around:45000,{lat},{lon}););"
                f"out body 14;")
    try:
        r = requests.post("https://overpass-api.de/api/interpreter",
                          data={"data": consulta}, headers=CAB, timeout=25)
        if r.status_code != 200:
            return []
        sitios = []
        for e in r.json().get("elements", []):
            nombre = (e.get("tags") or {}).get("name")
            if nombre:
                sitios.append({"nombre": nombre,
                               "lat": e["lat"], "lon": e["lon"],
                               "tipo": e["tags"].get("place")})
        # Las ciudades primero, despues los pueblos
        sitios.sort(key=lambda s: 0 if s["tipo"] == "city" else 1)
        return sitios[:limite]
    except Exception:
        return []
