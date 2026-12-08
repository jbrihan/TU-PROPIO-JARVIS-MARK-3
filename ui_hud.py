"""
INTERFAZ HUD "MARK 3" - panel completo estilo Iron Man.

Render de alta calidad: todo se dibuja con campos de distancia sobre buffers
numpy (antialiasing real + glow), no con lineas planas de tkinter.

  - El fondo (marcos, reglillas, adornos) se renderiza UNA vez al arrancar.
  - El centro (esfera + anillos + arcos) se rerenderiza en cada cuadro.
  - Los medidores circulares se rerenderizan solo cuando cambia el valor.

La esfera SIEMPRE es del mismo azul: los estados solo cambian el brillo.
ESC para salir.
"""
import math
import queue
import random
import threading
import time
import tkinter as tk
from datetime import datetime

import numpy as np
import psutil

from esfera import RenderEsfera
from hud_render import Lienzo

FONDO = "#01030a"
AZUL = (70, 165, 255)
AZUL_HEX = "#46a5ff"
CIUDAD_CLIMA = "Lima"   # cambia esto por tu ciudad

BRILLO = {"dormido": 0.55, "escuchando": 0.95, "pensando": 1.35, "hablando": 1.85}
ETIQUETAS = {"dormido": "EN ESPERA", "escuchando": "ESCUCHANDO",
             "pensando": "PROCESANDO", "hablando": "RESPONDIENDO"}

DIAS = ["LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO"]
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


def at(f, color=AZUL_HEX):
    h = color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * f))) for c in rgb)


class JarvisHUD:
    def __init__(self, pantalla_completa=True):
        self.root = tk.Tk()
        self.root.title("MARK 3")
        self.root.configure(bg=FONDO)
        if pantalla_completa:
            self.root.attributes("-fullscreen", True)
        else:
            self.root.geometry("1400x820")
        self.root.update_idletasks()

        self.W = self.root.winfo_screenwidth()
        self.H = self.root.winfo_screenheight()
        self.root.bind("<Escape>", lambda e: self._cerrar())
        self.root.bind("<F11>", lambda e: self.root.attributes(
            "-fullscreen", not self.root.attributes("-fullscreen")))

        self.estado = "dormido"
        self.t = 0.0
        self.brillo = BRILLO["dormido"]
        self.brillo_obj = self.brillo
        self.cola = queue.Queue()
        self.cerrado = False
        self.log_lineas = []
        self.stats = {"cpu": 0.0, "ram": 0.0, "disco": 0.0}
        self.clima = {"temp": "--", "desc": "consultando..."}

        self.canvas = tk.Canvas(self.root, bg=FONDO, highlightthickness=0,
                                width=self.W, height=self.H)
        self.canvas.pack(fill="both", expand=True)

        # --- Geometria ---
        self.cx, self.cy = self.W // 2, int(self.H * 0.41)
        self.R = int(min(self.W, self.H) * 0.105)
        self.esfera = RenderEsfera(self.R)

        # Radio del area animada: solo debe cubrir arcos (3.3R) y anillos (2.3R).
        # Las marcas radiales exteriores van en el fondo estatico.
        self.RC = int(self.R * 3.45)
        self.SC = self.RC * 2                    # lado de la imagen central
        self.cx0 = self.cx - self.RC             # esquina de esa imagen
        self.cy0 = self.cy - self.RC

        self._layout()
        self._particulas()

        # --- Fondo estatico de alta calidad (una sola vez) ---
        self.bg_arr, self.bg_foto = self._render_fondo()
        self.canvas.create_image(0, 0, anchor="nw", image=self.bg_foto)

        # Recorte del fondo bajo el area central (para componer sin tapar)
        self.bg_centro = self.bg_arr[self.cy0:self.cy0 + self.SC,
                                     self.cx0:self.cx0 + self.SC].copy()

        self.lienzo_centro = Lienzo(self.SC, self.SC)
        self.item_centro = self.canvas.create_image(self.cx0, self.cy0,
                                                    anchor="nw", image=None)
        self._foto_centro = None

        # Medidores (se recalculan solo si cambia el valor)
        self._cache_med = {}
        self._fotos_med = {}
        self.items_med = {}
        for nombre, (mx, my, mr) in self.medidores.items():
            self.items_med[nombre] = self.canvas.create_image(mx, my, image=None)

        self.root.protocol("WM_DELETE_WINDOW", self._cerrar)
        threading.Thread(target=self._hilo_datos, daemon=True).start()
        self.root.after(16, self._animar)
        self.root.after(40, self._procesar_cola)

    # ------------------- Distribucion -------------------

    def _layout(self):
        W, H = self.W, self.H
        self.p_fecha = (40, 130, 340, 300)
        self.p_sist = (40, 322, 340, 566)
        self.p_clima = (W - 340, 130, W - 40, 300)
        self.p_disco = (W - 340, 322, W - 40, 500)
        self.p_log = (40, H - 200, W - 40, H - 44)

        x1, y1, x2, y2 = self.p_sist
        self.medidores = {
            "cpu": ((x1 + x2) // 2 - 66, y1 + 74, 46),
            "ram": ((x1 + x2) // 2 + 66, y1 + 74, 46),
        }
        dx1, dy1, dx2, dy2 = self.p_disco
        self.medidores["disco"] = ((dx1 + dx2) // 2, dy1 + 88, 54)

    def _particulas(self):
        self.parts = [{"x": random.uniform(0, self.W), "y": random.uniform(0, self.H),
                       "vx": random.uniform(-.18, .18), "vy": random.uniform(-.28, -.05),
                       "r": random.uniform(.7, 1.9), "b": random.uniform(.12, .45)}
                      for _ in range(55)]

    # ------------------- Fondo estatico -------------------

    def _render_fondo(self):
        W, H = self.W, self.H
        L = Lienzo(W, H)

        # Reglilla superior
        for i in range(31):
            x = 60 + i * ((W - 120) / 30)
            L.linea(x, 10, x, 10 + (14 if i % 5 == 0 else 7), 1.3, AZUL,
                    0.7 if i % 5 == 0 else 0.4)

        # Linea bajo el titulo
        L.linea(W // 2 - 210, 86, W // 2 + 210, 86, 1.5, AZUL, 0.6)
        L.linea(W // 2 - 60, 90, W // 2 + 60, 90, 1.2, AZUL, 0.35)

        # Paneles
        for p in (self.p_fecha, self.p_sist, self.p_clima, self.p_disco, self.p_log):
            L.panel(*p, corte=18, grosor=1.7, color=AZUL, alpha=0.8, fondo=0.075)

        # Separadores internos de los paneles
        for (x1, y1, x2, y2) in (self.p_fecha, self.p_sist, self.p_clima,
                                 self.p_disco, self.p_log):
            L.linea(x1 + 20, y1 + 22, x2 - 20, y1 + 22, 1.1, AZUL, 0.28)

        # Adornos del area central (estaticos)
        L.anillo(self.cx, self.cy, self.R * 3.62, 1.4, AZUL, 0.30)
        L.marcas_radiales(self.cx, self.cy, self.R * 3.66, 72, 7, 15, 6,
                          1.4, AZUL, 0.35)
        L.anillo(self.cx, self.cy, self.R * 2.62, 1.2, AZUL, 0.22)

        # Esquinas HUD
        m, Lg = 22, 78
        for (ex, ey, sx, sy) in ((m, m, 1, 1), (W - m, m, -1, 1),
                                 (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            L.linea(ex, ey, ex + Lg * sx, ey, 2.2, AZUL, 0.85)
            L.linea(ex, ey, ex, ey + Lg * sy, 2.2, AZUL, 0.85)
            L.linea(ex + 8 * sx, ey + 14 * sy, ex + 8 * sx, ey + 40 * sy, 1.4, AZUL, 0.4)

        L.glow(radio=8, fuerza=0.55, pasos=2)

        arr = np.clip(L.buf, 0, 255).astype(np.uint8)
        foto = tk.PhotoImage(data=f"P6 {W} {H} 255 ".encode() + arr.tobytes(),
                             format="PPM")
        return arr, foto

    # ------------------- Datos en segundo plano -------------------

    def _hilo_datos(self):
        ultimo = 0.0
        while not self.cerrado:
            try:
                self.stats["cpu"] = psutil.cpu_percent(interval=None)
                self.stats["ram"] = psutil.virtual_memory().percent
                self.stats["disco"] = psutil.disk_usage("C:/").percent
            except Exception:
                pass
            if time.time() - ultimo > 600:
                ultimo = time.time()
                try:
                    import requests
                    r = requests.get(f"https://wttr.in/{CIUDAD_CLIMA}?format=%t|%C",
                                     timeout=8)
                    temp, _, desc = r.text.strip().partition("|")
                    self.clima = {"temp": temp.strip().replace("+", ""),
                                  "desc": desc.strip()[:24]}
                except Exception:
                    self.clima = {"temp": "--", "desc": "sin conexion"}
            time.sleep(1)

    # ------------------- API publica -------------------

    def set_estado(self, e):
        self.cola.put(("estado", e))

    def log(self, quien, msg):
        self.cola.put(("log", (quien, msg)))

    def cerrar(self):
        self.cola.put(("cerrar", None))

    def run(self):
        self.root.mainloop()

    # ------------------- Interno -------------------

    def _cerrar(self):
        self.cerrado = True
        try:
            self.root.destroy()
        except Exception:
            pass

    def _procesar_cola(self):
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "estado":
                    self.estado = dato
                    self.brillo_obj = BRILLO.get(dato, 0.6)
                elif tipo == "log":
                    quien, msg = dato
                    pre = {"tu": "TU", "jarvis": "MARK 3", "sys": "SIS"}[quien]
                    for tr in self._partir(msg, 150):
                        self.log_lineas.append((pre, tr))
                    self.log_lineas = self.log_lineas[-5:]
                elif tipo == "cerrar":
                    self._cerrar()
                    return
        except queue.Empty:
            pass
        if not self.cerrado:
            self.root.after(40, self._procesar_cola)

    @staticmethod
    def _partir(texto, n):
        out, linea = [], ""
        for p in texto.split():
            if len(linea) + len(p) + 1 > n:
                out.append(linea)
                linea = p
            else:
                linea = f"{linea} {p}".strip()
        if linea:
            out.append(linea)
        return out or [""]

    # ------------------- Medidores circulares -------------------

    def _medidor(self, nombre, valor):
        """Renderiza un medidor solo si su valor cambio (ahorra CPU)."""
        clave = round(valor)
        if self._cache_med.get(nombre) == clave:
            return
        self._cache_med[nombre] = clave

        _, _, r = self.medidores[nombre]
        S = int((r + 22) * 2)
        c = S / 2
        L = Lienzo(S, S)
        L.anillo(c, c, r, 2.2, AZUL, 0.25)                       # pista
        if valor > 0.5:
            L.anillo(c, c, r, 6.5, AZUL, 1.0, desde=90, extension=-3.59 * valor)
        L.anillo(c, c, r - 13, 1.2, AZUL, 0.28)
        L.marcas_radiales(c, c, r + 6, 36, 4, 9, 3, 1.2, AZUL, 0.4)
        L.glow(radio=5, fuerza=0.5, pasos=1)

        arr = np.clip(L.buf, 0, 255).astype(np.uint8)
        self._fotos_med[nombre] = tk.PhotoImage(
            data=f"P6 {S} {S} 255 ".encode() + arr.tobytes(), format="PPM")
        self.canvas.itemconfig(self.items_med[nombre],
                               image=self._fotos_med[nombre])

    # ------------------- Area central animada -------------------

    def _render_centro(self):
        L = self.lienzo_centro
        np.copyto(L.buf, self.bg_centro)          # parte del fondo estatico
        c = self.RC
        b = self.brillo

        # Arcos giratorios
        for rad, vel, tramos, gr in ((2.9, 0.30, 3, 2.4), (3.3, -0.18, 5, 1.8)):
            RR = self.R * rad
            base = math.degrees(self.t * vel) % 360
            for s in range(tramos):
                L.anillo(c, c, RR, gr, AZUL, 0.30 + 0.30 * b,
                         desde=base + s * (360 / tramos),
                         extension=360 / tramos - 16)

        # Anillos orbitales 3D
        N = 40
        for k, (rad, inc, vel) in enumerate([(1.6, 1.15, .5), (1.95, -.7, -.35),
                                             (2.3, .4, .22)]):
            giro = self.t * vel
            ci, si = math.cos(inc), math.sin(inc)
            cg, sg = math.cos(giro), math.sin(giro)
            RR = self.R * rad
            px, py, pz = [], [], []
            for i in range(N):
                a = 2 * math.pi * i / N
                x0, y0 = math.cos(a) * RR, math.sin(a) * RR
                y2, z2 = y0 * ci, y0 * si
                px.append(c + x0 * cg + z2 * sg)
                py.append(c + y2)
                pz.append((-x0 * sg + z2 * cg) / RR)
            for i in range(N):
                j = (i + 1) % N
                prof = (pz[i] + 1) / 2
                L.linea(px[i], py[i], px[j], py[j],
                        1.2 + prof * 1.6, AZUL,
                        min(1.0, (0.12 + prof * 0.55) * (0.5 + b * 0.4)))
            idx = int((self.t * 9 + k * 13) % N)
            L.disco(px[idx], py[idx], 2.5 + (pz[idx] + 1) / 2 * 3.0, AZUL,
                    min(1.0, 0.75 * b))

        # Esfera 3D compuesta en el centro
        e = self.esfera
        Se = e.S
        o = c - Se // 2
        e.render_en(L.buf, o, o, self.t, b)

        arr = np.clip(L.buf, 0, 255).astype(np.uint8)
        self._foto_centro = tk.PhotoImage(
            data=f"P6 {self.SC} {self.SC} 255 ".encode() + arr.tobytes(), format="PPM")
        self.canvas.itemconfig(self.item_centro, image=self._foto_centro)

    # ------------------- Bucle principal -------------------

    def _animar(self):
        if self.cerrado:
            return
        self.t += 0.04
        self.brillo += (self.brillo_obj - self.brillo) * 0.09
        c, W, H = self.canvas, self.W, self.H
        c.delete("anim")
        ahora = datetime.now()

        self._render_centro()
        for n in ("cpu", "ram", "disco"):
            self._medidor(n, self.stats[n])

        # Particulas
        for p in self.parts:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            if p["y"] < -5:
                p["y"], p["x"] = H + 5, random.uniform(0, W)
            c.create_oval(p["x"] - p["r"], p["y"] - p["r"], p["x"] + p["r"],
                          p["y"] + p["r"], fill=at(min(1, p["b"] * self.brillo)),
                          outline="", tags="anim")

        # Titulo y estado
        c.create_text(W // 2, 60, text="M A R K   1", fill=at(1.0),
                      font=("Consolas", 27, "bold"), tags="anim")
        c.create_text(W // 2, 108, text="SISTEMA DE ASISTENCIA PERSONAL",
                      fill=at(0.5), font=("Consolas", 9), tags="anim")
        c.create_text(W // 2, 134, text=f"[  {ETIQUETAS.get(self.estado, '')}  ]",
                      fill=at(min(1, 0.55 + self.brillo * 0.3)),
                      font=("Consolas", 14, "bold"), tags="anim")

        # Panel FECHA / HORA
        x1, y1, x2, y2 = self.p_fecha
        c.create_text(x1 + 20, y1 + 12, anchor="w", text="FECHA / HORA",
                      fill=at(0.7), font=("Consolas", 9, "bold"), tags="anim")
        c.create_text((x1 + x2) // 2, y1 + 62, text=ahora.strftime("%H:%M:%S"),
                      fill=at(1.0), font=("Consolas", 33, "bold"), tags="anim")
        c.create_text((x1 + x2) // 2, y1 + 102, text=DIAS[ahora.weekday()],
                      fill=at(0.72), font=("Consolas", 12, "bold"), tags="anim")
        c.create_text((x1 + x2) // 2, y1 + 130,
                      text=f"{ahora.day:02d} DE {MESES[ahora.month - 1]} {ahora.year}",
                      fill=at(0.55), font=("Consolas", 10), tags="anim")

        # Panel SISTEMA
        x1, y1, x2, y2 = self.p_sist
        c.create_text(x1 + 20, y1 + 12, anchor="w", text="SISTEMA",
                      fill=at(0.7), font=("Consolas", 9, "bold"), tags="anim")
        for n, et in (("cpu", "CPU"), ("ram", "RAM")):
            mx, my, _ = self.medidores[n]
            c.create_text(mx, my - 5, text=f"{self.stats[n]:.0f}%", fill=at(1.0),
                          font=("Consolas", 14, "bold"), tags="anim")
            c.create_text(mx, my + 15, text=et, fill=at(0.55),
                          font=("Consolas", 9), tags="anim")
        c.create_text(x1 + 24, y2 - 30, anchor="w",
                      text=f"MEM {psutil.virtual_memory().used / 1e9:.1f} / "
                           f"{psutil.virtual_memory().total / 1e9:.0f} GB",
                      fill=at(0.55), font=("Consolas", 10), tags="anim")

        # Panel CLIMA
        x1, y1, x2, y2 = self.p_clima
        c.create_text(x1 + 20, y1 + 12, anchor="w", text="CLIMA",
                      fill=at(0.7), font=("Consolas", 9, "bold"), tags="anim")
        c.create_text((x1 + x2) // 2, y1 + 66, text=self.clima["temp"],
                      fill=at(1.0), font=("Consolas", 37, "bold"), tags="anim")
        c.create_text((x1 + x2) // 2, y1 + 108, text=self.clima["desc"].upper(),
                      fill=at(0.68), font=("Consolas", 10), tags="anim")
        c.create_text((x1 + x2) // 2, y1 + 136, text=CIUDAD_CLIMA.upper(),
                      fill=at(0.5), font=("Consolas", 10, "bold"), tags="anim")

        # Panel ALMACENAMIENTO
        x1, y1, x2, y2 = self.p_disco
        c.create_text(x1 + 20, y1 + 12, anchor="w", text="ALMACENAMIENTO",
                      fill=at(0.7), font=("Consolas", 9, "bold"), tags="anim")
        mx, my, _ = self.medidores["disco"]
        c.create_text(mx, my - 6, text=f"{self.stats['disco']:.0f}%", fill=at(1.0),
                      font=("Consolas", 16, "bold"), tags="anim")
        c.create_text(mx, my + 16, text="DISCO C:", fill=at(0.55),
                      font=("Consolas", 9), tags="anim")

        # Registro
        x1, y1, x2, y2 = self.p_log
        c.create_text(x1 + 20, y1 + 12, anchor="w", text="REGISTRO",
                      fill=at(0.7), font=("Consolas", 9, "bold"), tags="anim")
        y = y1 + 42
        for pre, linea in self.log_lineas:
            b = 0.95 if pre == "MARK 3" else (0.75 if pre == "TU" else 0.42)
            c.create_text(x1 + 26, y, anchor="w", text=f"{pre:>6} > {linea}",
                          fill=at(b), font=("Consolas", 11), tags="anim")
            y += 20

        self.root.after(16, self._animar)
