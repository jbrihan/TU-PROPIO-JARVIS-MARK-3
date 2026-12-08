"""
LOS OJOS de MARK 2.

Capturan la pantalla y la webcam y las devuelven como JPEG en base64, listas
para mandarselas a Claude (que interpreta imagenes). Quien las mira y las
comenta es el cerebro (brain.py); aca solo se capturan y se comprimen.

Necesita:
  - Pillow          -> captura de pantalla   (pip install pillow)
  - opencv-python    -> camara web            (pip install opencv-python)
"""
import base64
import io

MAX_LADO = 1280      # se reduce la imagen a este lado mayor: menos datos, mas rapido
CALIDAD = 70         # calidad JPEG (0-100); 70 es nitido y liviano


def _pil_a_jpeg_base64(img, max_lado=MAX_LADO, calidad=CALIDAD) -> str:
    from PIL import Image
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    w, h = img.size
    escala = min(1.0, max_lado / max(w, h))
    if escala < 1.0:
        img = img.resize((max(1, int(w * escala)), max(1, int(h * escala))),
                         Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=calidad)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def capturar_pantalla(todas_las_pantallas: bool = False):
    """Devuelve (media_type, base64) de una captura de pantalla.

    Lanza si Pillow no esta instalado o la captura falla.
    """
    from PIL import ImageGrab
    img = ImageGrab.grab(all_screens=todas_las_pantallas)
    return "image/jpeg", _pil_a_jpeg_base64(img)


def capturar_camara(indice: int = 0, calentar: int = 10):
    """Devuelve (media_type, base64) de un fotograma de la webcam, o None.

    `calentar` descarta los primeros fotogramas: casi todas las camaras
    entregan negro o desenfocado hasta que el sensor ajusta exposicion y foco.
    """
    try:
        import cv2
    except Exception:
        return None

    # CAP_DSHOW abre bastante mas rapido que el backend por defecto en Windows.
    cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
    try:
        if not cap.isOpened():
            return None
        marco = None
        for _ in range(max(1, calentar)):
            ok, f = cap.read()
            if ok and f is not None:
                marco = f
        if marco is None:
            return None

        h, w = marco.shape[:2]
        escala = min(1.0, MAX_LADO / max(w, h))
        if escala < 1.0:
            marco = cv2.resize(marco, (int(w * escala), int(h * escala)),
                               interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode(".jpg", marco,
                               [int(cv2.IMWRITE_JPEG_QUALITY), CALIDAD])
        if not ok:
            return None
        return "image/jpeg", base64.b64encode(jpg.tobytes()).decode("ascii")
    finally:
        cap.release()
