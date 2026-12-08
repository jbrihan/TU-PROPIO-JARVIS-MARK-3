"""
Motor de dibujo HUD de alta calidad.

tkinter dibuja lineas dentadas (sin antialiasing) y planas (sin glow), que es
lo que hace ver "rudimentaria" una interfaz. Este modulo dibuja con campos de
distancia (SDF) sobre un buffer numpy: bordes suaves reales y resplandor.

Cada primitiva solo calcula su rectangulo delimitador, asi que es rapido
incluso a pantalla completa.
"""
import math

import numpy as np


class Lienzo:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.buf = np.zeros((H, W, 3), dtype=np.float32)

    # ---------------- utilidades internas ----------------

    def _bbox(self, x1, y1, x2, y2, margen):
        """Recorta un rectangulo a los limites del lienzo."""
        ax = max(0, int(math.floor(min(x1, x2) - margen)))
        ay = max(0, int(math.floor(min(y1, y2) - margen)))
        bx = min(self.W, int(math.ceil(max(x1, x2) + margen)))
        by = min(self.H, int(math.ceil(max(y1, y2) + margen)))
        return ax, ay, bx, by

    @staticmethod
    def _malla(ax, ay, bx, by):
        ys, xs = np.mgrid[ay:by, ax:bx]
        return xs.astype(np.float32), ys.astype(np.float32)

    def _pintar(self, ax, ay, bx, by, intensidad, color):
        if bx <= ax or by <= ay:
            return
        col = np.asarray(color, dtype=np.float32)
        region = self.buf[ay:by, ax:bx]
        # Mezcla adititva con saturacion suave (evita bordes quemados)
        np.add(region, intensidad[:, :, None] * col, out=region)

    # ---------------- primitivas ----------------

    def linea(self, x1, y1, x2, y2, grosor=1.0, color=(70, 165, 255), alpha=1.0):
        m = grosor + 2
        ax, ay, bx, by = self._bbox(x1, y1, x2, y2, m)
        if bx <= ax or by <= ay:
            return
        xs, ys = self._malla(ax, ay, bx, by)
        dx, dy = x2 - x1, y2 - y1
        largo2 = dx * dx + dy * dy
        if largo2 < 1e-6:
            return
        t = np.clip(((xs - x1) * dx + (ys - y1) * dy) / largo2, 0.0, 1.0)
        d = np.hypot(xs - (x1 + t * dx), ys - (y1 + t * dy))
        i = np.clip(grosor / 2.0 + 0.5 - d, 0.0, 1.0) * alpha
        self._pintar(ax, ay, bx, by, i, color)

    def anillo(self, cx, cy, r, grosor=1.0, color=(70, 165, 255), alpha=1.0,
               desde=None, extension=None):
        """Circulo o arco. Angulos en grados, 0 = derecha, sentido antihorario."""
        m = grosor + 2
        es_arco = (desde is not None and extension is not None
                   and abs(extension) < 359.9)
        if es_arco:
            # Rectangulo ajustado al arco: muestrea el trazo en vez de usar el
            # circulo completo. Un arco de 100 grados cuesta ~1/4 que el circulo.
            n = max(8, int(abs(extension) / 6) + 2)
            angs = [math.radians(desde + extension * k / n) for k in range(n + 1)]
            xs = [cx + math.cos(a) * r for a in angs]
            ys = [cy - math.sin(a) * r for a in angs]
            ax, ay, bx, by = self._bbox(min(xs), min(ys), max(xs), max(ys), m)
        else:
            ax, ay, bx, by = self._bbox(cx - r, cy - r, cx + r, cy + r, m)
        if bx <= ax or by <= ay:
            return
        xs, ys = self._malla(ax, ay, bx, by)
        dx, dy = xs - cx, ys - cy
        d = np.abs(np.hypot(dx, dy) - r)
        i = np.clip(grosor / 2.0 + 0.5 - d, 0.0, 1.0)

        if desde is not None and extension is not None and abs(extension) < 359.9:
            ang = np.degrees(np.arctan2(-dy, dx)) % 360.0
            rel = (ang - desde) % 360.0
            if extension >= 0:
                dentro = rel <= extension
                borde = np.minimum(rel, np.abs(extension - rel))
            else:
                rel2 = (desde - ang) % 360.0
                dentro = rel2 <= -extension
                borde = np.minimum(rel2, np.abs(-extension - rel2))
            # Suaviza los extremos del arco (antialiasing angular)
            suave = np.clip(borde * (math.pi * r / 180.0), 0.0, 1.0)
            i = i * np.where(dentro, suave, 0.0)

        self._pintar(ax, ay, bx, by, i * alpha, color)

    def disco(self, cx, cy, r, color=(70, 165, 255), alpha=1.0):
        ax, ay, bx, by = self._bbox(cx - r, cy - r, cx + r, cy + r, 2)
        if bx <= ax or by <= ay:
            return
        xs, ys = self._malla(ax, ay, bx, by)
        d = np.hypot(xs - cx, ys - cy)
        i = np.clip(r + 0.5 - d, 0.0, 1.0) * alpha
        self._pintar(ax, ay, bx, by, i, color)

    def relleno(self, x1, y1, x2, y2, color=(70, 165, 255), alpha=0.05):
        ax, ay = max(0, int(x1)), max(0, int(y1))
        bx, by = min(self.W, int(x2)), min(self.H, int(y2))
        if bx <= ax or by <= ay:
            return
        i = np.full((by - ay, bx - ax), alpha, dtype=np.float32)
        self._pintar(ax, ay, bx, by, i, color)

    def degradado_v(self, x1, y1, x2, y2, color=(70, 165, 255), a1=0.10, a2=0.0):
        """Relleno con degradado vertical (da profundidad a los paneles)."""
        ax, ay = max(0, int(x1)), max(0, int(y1))
        bx, by = min(self.W, int(x2)), min(self.H, int(y2))
        if bx <= ax or by <= ay:
            return
        g = np.linspace(a1, a2, by - ay, dtype=np.float32)[:, None]
        i = np.repeat(g, bx - ax, axis=1)
        self._pintar(ax, ay, bx, by, i, color)

    def panel(self, x1, y1, x2, y2, corte=16, grosor=1.6,
              color=(70, 165, 255), alpha=0.85, fondo=0.07):
        """Marco con esquinas recortadas (estilo HUD)."""
        if fondo > 0:
            self.degradado_v(x1, y1, x2, y2, color, fondo, fondo * 0.15)
        p = [(x1 + corte, y1), (x2 - corte, y1), (x2, y1 + corte), (x2, y2 - corte),
             (x2 - corte, y2), (x1 + corte, y2), (x1, y2 - corte), (x1, y1 + corte)]
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            self.linea(a[0], a[1], b[0], b[1], grosor, color, alpha)

    def marcas_radiales(self, cx, cy, r, cantidad=72, largo=7, largo_mayor=14,
                        cada=6, grosor=1.4, color=(70, 165, 255), alpha=0.6,
                        desfase=0.0):
        for k in range(cantidad):
            a = math.radians(desfase + k * 360.0 / cantidad)
            L = largo_mayor if k % cada == 0 else largo
            ca, sa = math.cos(a), math.sin(a)
            self.linea(cx + ca * r, cy + sa * r,
                       cx + ca * (r + L), cy + sa * (r + L),
                       grosor, color, alpha if k % cada else alpha * 1.5)

    # ---------------- post-proceso ----------------

    def glow(self, radio=9, fuerza=0.62, pasos=2):
        """Anade resplandor: desenfoca una copia y la suma al original.

        Es lo que separa un HUD 'plano' de uno que parece emitir luz.
        """
        b = self.buf.copy()
        for _ in range(pasos):
            b = self._desenfoque(b, radio)
        self.buf += b * fuerza

    @staticmethod
    def _desenfoque(a, r):
        """Desenfoque de caja separable usando sumas acumuladas (rapido)."""
        k = 2 * r + 1
        # Horizontal
        pad = np.pad(a, ((0, 0), (r + 1, r), (0, 0)), mode="edge")
        c = np.cumsum(pad, axis=1)
        a = (c[:, k:, :] - c[:, :-k, :]) / k
        # Vertical
        pad = np.pad(a, ((r + 1, r), (0, 0), (0, 0)), mode="edge")
        c = np.cumsum(pad, axis=0)
        return (c[k:, :, :] - c[:-k, :, :]) / k

    def a_ppm(self):
        arr = np.clip(self.buf, 0, 255).astype(np.uint8)
        return f"P6 {self.W} {self.H} 255 ".encode() + arr.tobytes()
