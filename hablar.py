"""
NORMALIZACION DE TEXTO PARA VOZ.

Convierte lo que se escribe a como se DICE en español, antes de mandarlo al
motor de voz. Sin esto suena a maquina leyendo datos:

    "$26,450"            -> "veintiseis mil cuatrocientos cincuenta dolares"
    "www.infodolar.com"  -> "triple doble ve punto infodolar punto com"
    "18°C"               -> "dieciocho grados"
    "65%"                -> "sesenta y cinco por ciento"
"""
import re

UNIDADES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete",
            "ocho", "nueve", "diez", "once", "doce", "trece", "catorce",
            "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve",
            "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro",
            "veinticinco", "veintiséis", "veintisiete", "veintiocho",
            "veintinueve"]
DECENAS = {30: "treinta", 40: "cuarenta", 50: "cincuenta", 60: "sesenta",
           70: "setenta", 80: "ochenta", 90: "noventa"}
CENTENAS = {100: "cien", 200: "doscientos", 300: "trescientos",
            400: "cuatrocientos", 500: "quinientos", 600: "seiscientos",
            700: "setecientos", 800: "ochocientos", 900: "novecientos"}


def numero_a_palabras(n: int) -> str:
    """Escribe un entero en palabras (hasta miles de millones)."""
    if n < 0:
        return "menos " + numero_a_palabras(-n)
    if n < 30:
        return UNIDADES[n]
    if n < 100:
        d, r = divmod(n, 10)
        base = DECENAS[d * 10]
        return base if r == 0 else f"{base} y {UNIDADES[r]}"
    if n < 1000:
        c, r = divmod(n, 100)
        if n == 100:
            return "cien"
        base = CENTENAS[c * 100] if c > 1 else "ciento"
        return base if r == 0 else f"{base} {numero_a_palabras(r)}"
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        base = "mil" if m == 1 else f"{numero_a_palabras(m)} mil"
        return base if r == 0 else f"{base} {numero_a_palabras(r)}"
    if n < 1_000_000_000:
        m, r = divmod(n, 1_000_000)
        base = "un millón" if m == 1 else f"{numero_a_palabras(m)} millones"
        return base if r == 0 else f"{base} {numero_a_palabras(r)}"
    m, r = divmod(n, 1_000_000_000)
    base = "mil millones" if m == 1 else f"{numero_a_palabras(m)} mil millones"
    return base if r == 0 else f"{base} {numero_a_palabras(r)}"


def _decimal_a_palabras(entero: str, decimal: str) -> str:
    """3.65 -> 'tres punto sesenta y cinco'."""
    txt = numero_a_palabras(int(entero))
    dec = decimal.rstrip("0") or "0"
    if len(dec) <= 2:
        # Dos cifras se dicen como numero: "punto sesenta y cinco"
        valor = int(dec) if len(dec) == 2 else int(dec) * 10
        if len(dec) == 1:
            return f"{txt} punto {numero_a_palabras(int(dec))}"
        return f"{txt} punto {numero_a_palabras(valor)}"
    # Mas cifras: se deletrean
    return f"{txt} punto " + " ".join(numero_a_palabras(int(c)) for c in dec)


# ---------------- direcciones web ----------------

_LETRAS = {"w": "doble ve", "y": "i griega", "h": "hache", "j": "jota",
           "q": "cu", "v": "ve", "z": "zeta"}


def _deletrear(palabra: str) -> str:
    return " ".join(_LETRAS.get(c, c) for c in palabra)


def _url_a_palabras(m) -> str:
    url = m.group(0)
    url = re.sub(r"^https?://", "", url).rstrip("/.,;:")
    partes = []
    for trozo in url.split("/"):
        if not trozo:
            continue
        if partes:
            partes.append("barra")
        for i, seg in enumerate(trozo.split(".")):
            if i:
                partes.append("punto")
            s = seg.lower()
            if s == "www":
                partes.append("triple doble ve")
            else:
                # Los dominios cortos (.pe, .com) se leen tal cual: en español
                # suenan bien y deletrearlos queda peor ("p e").
                partes.append(seg)
    return " ".join(partes)


# ---------------- normalizador principal ----------------

MONEDAS = {"$": "dólares", "US$": "dólares", "USD": "dólares",
           "S/": "soles", "S/.": "soles", "PEN": "soles",
           "€": "euros", "EUR": "euros"}


def _misma_moneda(siguiente: str, plural: str, raiz: str) -> bool:
    """¿La palabra que sigue al numero ya nombra esa misma moneda?"""
    import unicodedata
    s = unicodedata.normalize("NFD", siguiente.strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    r = unicodedata.normalize("NFD", raiz.lower())
    r = "".join(c for c in r if unicodedata.category(c) != "Mn")
    return s.startswith(r)

SIMBOLOS = [
    (r"\s*&\s*", " y "),
    (r"\s*\+\s*", " más "),
    (r"(?<=\d)\s*[-–]\s*(?=\d)", " a "),      # rangos: 3-5 -> "3 a 5"
    (r"\s*@\s*", " arroba "),
    (r"\s*#\s*", " numeral "),
]


def normalizar(texto: str) -> str:
    """Deja el texto listo para que suene natural al hablarlo."""
    if not texto:
        return texto
    t = texto

    # 1) Direcciones web (antes que los numeros, para no romperlas)
    t = re.sub(r"\b(?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)+"
               r"(?:/[\w\-./?%&=#]*)?", _url_a_palabras, t)

    # 2) Horas: 14:35 -> "catorce treinta y cinco"
    def _hora(m):
        h, mi = int(m.group(1)), int(m.group(2))
        if mi == 0:
            return f"{numero_a_palabras(h)} en punto"
        return f"{numero_a_palabras(h)} {numero_a_palabras(mi)}"
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", _hora, t)

    # 3) Temperatura: 18°C / 18 °C
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s*°\s*[CcFf]?", r"\1 grados ", t)

    # 4) Porcentajes
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", r"\1 por ciento", t)

    # 5) Monedas antepuestas: $26,450 -> 26450 dólares
    #    Si la moneda ya viene escrita despues del numero ("$100 dolares"),
    #    no se agrega otra vez para no decirla duplicada.
    for simbolo, palabra in sorted(MONEDAS.items(), key=lambda x: -len(x[0])):
        raiz = palabra[:-2]        # "dólares" -> "dólar"; "soles" -> "sol"
        t = re.sub(
            re.escape(simbolo) + r"\s*(\d[\d.,]*)(\s*\w+)?",
            lambda m, p=palabra, r=raiz: (
                f"{m.group(1)}{m.group(2)}"
                if m.group(2) and _misma_moneda(m.group(2), p, r)
                else f"{m.group(1)} {p}{m.group(2) or ''}"),
            t)

    # 6) Separador de miles (coma o punto seguido de 3 cifras)
    t = re.sub(r"(?<=\d)[,.](?=\d{3}\b)", "", t)

    # 7) Numeros con decimales
    t = re.sub(r"\b(\d+)[.,](\d+)\b",
               lambda m: _decimal_a_palabras(m.group(1), m.group(2)), t)

    # 8) Numeros enteros
    def _entero(m):
        n = int(m.group(0))
        return numero_a_palabras(n) if n < 1_000_000_000_000 else m.group(0)
    t = re.sub(r"\b\d+\b", _entero, t)

    # 9) Simbolos sueltos
    for patron, reemplazo in SIMBOLOS:
        t = re.sub(patron, reemplazo, t)

    # 10) Limpieza de espacios
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    return t
