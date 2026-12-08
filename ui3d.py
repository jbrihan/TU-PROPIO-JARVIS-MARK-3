"""
INTERFAZ 3D de Jarvis: esfera de neutrones en pantalla completa.

Caracteristicas:
  - Pantalla completa (ESC para salir)
  - Esfera 3D real: sombreado por normales, plasma en rotacion y borde
    incandescente (efecto fresnel). Renderizada pixel por pixel con numpy.
  - SIEMPRE del mismo color azul. Los estados solo cambian el BRILLO:
        en espera  -> tenue        escuchando -> medio
        procesando -> intenso      respondiendo -> maximo
  - Fondo tecnologico: rejilla en perspectiva, anillos orbitales 3D,
    particulas y marcos HUD.
"""
import math
import queue
import random
import tkinter as tk

import numpy as np

# ---------------- Paleta (un solo color, solo cambia intensidad) ----------------
FONDO = "#01030a"
AZUL = np.array([70, 165, 255], dtype=np.float32)   # el color de Jarvis
AZUL_HEX = "#46a5ff"

# Brillo segun el estado (NO cambia el color, solo la intensidad)
BRILLO = {
    "dormido":    0.55,
    "escuchando": 0.95,
    "pensando":   1.35,
    "hablando":   1.85,
}
ETIQUETAS = {
    "dormido":    "EN ESPERA",
    "escuchando": "ESCUCHANDO",
    "pensando":   "PROCESANDO",
    "hablando":   "RESPONDIENDO",
}


def atenuar(hex_color, factor):
    """Oscurece un color hex multiplicando por un factor 0-1."""
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * factor))) for c in rgb)


class JarvisUI3D:
    def __init__(self, pantalla_completa=True):
        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S.")
        self.root.configure(bg=FONDO)

        if pantalla_completa:
            self.root.attributes("-fullscreen", True)
        else:
            self.root.geometry("1100x720")

        self.W = self.root.winfo_screenwidth()
        self.H = self.root.winfo_screenheight()

        # ESC o F11 para salir de pantalla completa / cerrar
        self.root.bind("<Escape>", lambda e: self._cerrar())
        self.root.bind("<F11>", lambda e: self.root.attributes(
            "-fullscreen", not self.root.attributes("-fullscreen")))

        self.estado = "dormido"
        self.t = 0.0
        self.brillo = BRILLO["dormido"]
        self.brillo_obj = BRILLO["dormido"]
        self.cola = queue.Queue()
        self.cerrado = False
        self.lineas_log = []

        self.canvas = tk.Canvas(self.root, bg=FONDO, highlightthickness=0,
                                width=self.W, height=self.H)
        self.canvas.pack(fill="both", expand=True)

        # Centro de la esfera (un poco arriba del medio, deja lugar al log)
        self.cx = self.W // 2
        self.cy = int(self.H * 0.44)

        self._preparar_esfera()
        self._preparar_particulas()
        self._dibujar_fondo_estatico()

        # Item de imagen donde se pinta la esfera
        self._foto = None
        self.item_esfera = self.canvas.create_image(self.cx, self.cy, image=None)

        self.root.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.root.after(16, self._animar)
        self.root.after(40, self._procesar_cola)

    # ---------------- Preparacion (se calcula una sola vez) ----------------

    def _preparar_esfera(self):
        """Precalcula la geometria 3D de la esfera: normales, mascara y halo."""
        self.R = int(min(self.W, self.H) * 0.155)      # radio de la esfera
        self.S = int(self.R * 3.0)                     # lienzo (esfera + halo)
        S, R = self.S, self.R

        ejes = np.arange(S, dtype=np.float32) - (S - 1) / 2.0
        X, Y = np.meshgrid(ejes, ejes)
        D = np.sqrt(X * X + Y * Y)
        self.r_norm = D / R

        # Mascara de la esfera y coordenadas de la normal en cada pixel
        self.mask = self.r_norm <= 1.0
        nx = (X / R)[self.mask]
        ny = (Y / R)[self.mask]
        nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
        self.nx, self.ny, self.nz = nx, ny, nz

        # Luz difusa (arriba-izquierda)
        luz = np.array([-0.45, -0.6, 0.66], dtype=np.float32)
        luz /= np.linalg.norm(luz)
        self.difusa = np.clip(nx * luz[0] + ny * luz[1] + nz * luz[2], 0, 1)

        # Borde incandescente (efecto fresnel): brilla donde la esfera "se dobla"
        self.fresnel = (1.0 - nz) ** 3.2

        # Halo exterior con caida exponencial
        fuera = np.clip(self.r_norm - 1.0, 0, None)
        self.halo = np.exp(-fuera * 4.2).astype(np.float32)
        self.halo[self.mask] = 0.0

        self.buffer = np.zeros((S, S, 3), dtype=np.float32)
        self.cabecera = f"P6 {S} {S} 255 ".encode()

    def _preparar_particulas(self):
        """Particulas que flotan en el fondo."""
        self.particulas = []
        for _ in range(70):
            self.particulas.append({
                "x": random.uniform(0, self.W),
                "y": random.uniform(0, self.H),
                "vx": random.uniform(-0.25, 0.25),
                "vy": random.uniform(-0.35, -0.06),
                "r": random.uniform(0.6, 2.0),
                "b": random.uniform(0.15, 0.6),
            })

    def _dibujar_fondo_estatico(self):
        """Rejilla en perspectiva + marcos HUD (se dibuja una sola vez)."""
        c, W, H = self.canvas, self.W, self.H
        col_tenue = atenuar(AZUL_HEX, 0.13)
        col_medio = atenuar(AZUL_HEX, 0.30)

        # Rejilla en perspectiva (piso tecnologico)
        horizonte = int(H * 0.62)
        for i in range(1, 26):
            f = i / 25.0
            y = horizonte + (H - horizonte) * (f ** 2.1)
            c.create_line(0, y, W, y, fill=col_tenue)
        for i in range(-18, 19):
            x_base = W / 2 + i * (W / 14)
            c.create_line(W / 2 + i * 26, horizonte, x_base, H, fill=col_tenue)

        # Rejilla superior tenue
        for x in range(0, W, 90):
            c.create_line(x, 0, x, horizonte, fill=atenuar(AZUL_HEX, 0.06))
        for y in range(0, horizonte, 90):
            c.create_line(0, y, W, y, fill=atenuar(AZUL_HEX, 0.06))

        # Marcos HUD en las esquinas
        m, L = 28, 90
        for (ex, ey, sx, sy) in ((m, m, 1, 1), (W - m, m, -1, 1),
                                 (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            c.create_line(ex, ey, ex + L * sx, ey, fill=col_medio, width=2)
            c.create_line(ex, ey, ex, ey + L * sy, fill=col_medio, width=2)

        c.create_text(m + 8, m + 26, anchor="nw", text="J.A.R.V.I.S.  v2.0",
                      fill=col_medio, font=("Consolas", 12, "bold"))
        c.create_text(W - m - 8, m + 26, anchor="ne", text="SISTEMA OPERATIVO  //  ESC PARA SALIR",
                      fill=col_medio, font=("Consolas", 10))

    # ---------------- API publica (segura desde otro hilo) ----------------

    def set_estado(self, estado):
        self.cola.put(("estado", estado))

    def log(self, quien, mensaje):
        self.cola.put(("log", (quien, mensaje)))

    def cerrar(self):
        self.cola.put(("cerrar", None))

    def run(self):
        self.root.mainloop()

    # ---------------- Interno ----------------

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
                    prefijo = {"tu": "TU", "jarvis": "JARVIS", "sys": "SIS"}[quien]
                    for trozo in self._partir(msg, 110):
                        self.lineas_log.append((prefijo, trozo))
                    self.lineas_log = self.lineas_log[-7:]
                elif tipo == "cerrar":
                    self._cerrar()
                    return
        except queue.Empty:
            pass
        if not self.cerrado:
            self.root.after(40, self._procesar_cola)

    @staticmethod
    def _partir(texto, n):
        palabras, linea, salida = texto.split(), "", []
        for p in palabras:
            if len(linea) + len(p) + 1 > n:
                salida.append(linea)
                linea = p
            else:
                linea = f"{linea} {p}".strip()
        if linea:
            salida.append(linea)
        return salida or [""]

    # ---------------- Render de la esfera 3D ----------------

    def _render_esfera(self):
        t, S = self.t, self.S
        nx, ny, nz = self.nx, self.ny, self.nz

        # Gira las coordenadas de superficie para que el plasma rote con la esfera
        ca, sa = math.cos(t * 0.45), math.sin(t * 0.45)
        rx = nx * ca + nz * sa
        rz = -nx * sa + nz * ca

        # Plasma: capas de ondas que fluyen sobre la superficie
        plasma = (np.sin(rx * 5.0 + t * 1.7)
                  + np.sin(ny * 6.2 - t * 1.1)
                  + np.sin((rx + ny + rz) * 4.1 + t * 2.3)
                  + np.sin(rz * 7.5 - t * 0.8))
        plasma = (plasma + 4.0) / 8.0          # normaliza a 0-1
        plasma = plasma ** 2.0                  # marca mas las venas brillantes

        # Latido sutil
        pulso = 1.0 + 0.06 * math.sin(t * 2.4) + 0.03 * math.sin(t * 5.1)

        # Intensidad final en la superficie de la esfera
        cuerpo = (0.16
                  + self.difusa * 0.34
                  + plasma * 0.46
                  + self.fresnel * 0.95)
        cuerpo *= self.brillo * pulso

        self.buffer[:] = 0.0
        # Halo exterior
        self.buffer += (self.halo * self.brillo * 0.42 * pulso)[:, :, None] * AZUL
        # Cuerpo de la esfera
        self.buffer[self.mask] = cuerpo[:, None] * AZUL

        arr = np.clip(self.buffer, 0, 255).astype(np.uint8)
        return tk.PhotoImage(data=self.cabecera + arr.tobytes(), format="PPM")

    # ---------------- Bucle de animacion ----------------

    def _animar(self):
        if self.cerrado:
            return
        self.t += 0.04
        self.brillo += (self.brillo_obj - self.brillo) * 0.09   # transicion suave

        c = self.canvas
        c.delete("anim")

        # --- Esfera 3D ---
        self._foto = self._render_esfera()
        c.itemconfig(self.item_esfera, image=self._foto)

        # --- Anillos orbitales 3D alrededor de la esfera ---
        self._dibujar_anillos()

        # --- Particulas flotantes ---
        for p in self.particulas:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            if p["y"] < -5:
                p["y"], p["x"] = self.H + 5, random.uniform(0, self.W)
            if p["x"] < -5 or p["x"] > self.W + 5:
                p["x"] = random.uniform(0, self.W)
            col = atenuar(AZUL_HEX, min(1.0, p["b"] * self.brillo))
            c.create_oval(p["x"] - p["r"], p["y"] - p["r"],
                          p["x"] + p["r"], p["y"] + p["r"],
                          fill=col, outline="", tags="anim")

        # --- Etiqueta de estado ---
        c.create_text(self.cx, self.cy + int(self.R * 1.95),
                      text=ETIQUETAS.get(self.estado, ""),
                      fill=atenuar(AZUL_HEX, min(1.0, 0.55 + self.brillo * 0.3)),
                      font=("Consolas", 16, "bold"), tags="anim")

        # --- Barra de nivel bajo el estado ---
        bw = int(self.R * 1.6)
        bx, by = self.cx - bw // 2, self.cy + int(self.R * 2.2)
        c.create_rectangle(bx, by, bx + bw, by + 4,
                           outline=atenuar(AZUL_HEX, 0.22), tags="anim")
        nivel = int(bw * min(1.0, self.brillo / BRILLO["hablando"]))
        c.create_rectangle(bx, by, bx + nivel, by + 4,
                           fill=atenuar(AZUL_HEX, 0.9), outline="", tags="anim")

        # --- Registro de conversacion (abajo) ---
        y = self.H - 150
        for prefijo, linea in self.lineas_log:
            brillo_txt = 0.85 if prefijo == "JARVIS" else (0.7 if prefijo == "TU" else 0.4)
            c.create_text(70, y, anchor="w", text=f"{prefijo:>6} > {linea}",
                          fill=atenuar(AZUL_HEX, brillo_txt),
                          font=("Consolas", 11), tags="anim")
            y += 19

        self.root.after(16, self._animar)

    def _dibujar_anillos(self):
        """Tres anillos orbitales inclinados girando alrededor de la esfera."""
        c = self.canvas
        N = 46
        ang = np.linspace(0, 2 * np.pi, N, endpoint=False)
        base = np.stack([np.cos(ang), np.sin(ang), np.zeros(N)], axis=1)

        for k, (radio, incl, vel) in enumerate([(1.55, 1.15, 0.55),
                                                (1.85, -0.75, -0.38),
                                                (2.15, 0.42, 0.24)]):
            giro = self.t * vel
            ci, si = math.cos(incl), math.sin(incl)
            cg, sg = math.cos(giro), math.sin(giro)

            p = base * (self.R * radio)
            # Inclinacion (rotacion en X)
            y2 = p[:, 1] * ci - p[:, 2] * si
            z2 = p[:, 1] * si + p[:, 2] * ci
            # Giro (rotacion en Y)
            x3 = p[:, 0] * cg + z2 * sg
            z3 = -p[:, 0] * sg + z2 * cg

            px = self.cx + x3
            py = self.cy + y2
            prof = (z3 / (self.R * radio) + 1) / 2   # 0 = atras, 1 = adelante

            for i in range(N):
                j = (i + 1) % N
                b = 0.12 + prof[i] * 0.55
                col = atenuar(AZUL_HEX, min(1.0, b * (0.55 + self.brillo * 0.4)))
                c.create_line(px[i], py[i], px[j], py[j], fill=col,
                              width=2 if prof[i] > 0.5 else 1, tags="anim")

            # Nodo brillante recorriendo el anillo
            idx = int((self.t * 9 + k * 15) % N)
            rr = 3 + prof[idx] * 3
            c.create_oval(px[idx] - rr, py[idx] - rr, px[idx] + rr, py[idx] + rr,
                          fill=atenuar(AZUL_HEX, min(1.0, 0.7 * self.brillo)),
                          outline="", tags="anim")
