"""
INTERFAZ de Jarvis: la esfera azul animada estilo Iron Man.

Ventana oscura con una esfera que reacciona segun el estado:
  - dormido   : azul tenue, latido lento
  - escuchando: cian brillante, ondas expandiendose
  - pensando  : ambar, anillos girando rapido
  - hablando  : azul electrico, pulso energico

Usa tkinter (viene incluido con Python, no hay que instalar nada).
"""
import math
import queue
import random
import tkinter as tk

FONDO = "#04060d"

# Color de la esfera segun el estado
COLORES = {
    "dormido":    "#1e5fff",
    "escuchando": "#00e5ff",
    "pensando":   "#ffb020",
    "hablando":   "#3ba6ff",
}
ETIQUETAS = {
    "dormido":    "EN ESPERA",
    "escuchando": "ESCUCHANDO",
    "pensando":   "PROCESANDO",
    "hablando":   "RESPONDIENDO",
}


def _hex_a_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_a_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb)


def mezclar(c1, c2, t):
    """Mezcla dos colores hex. t=0 -> c1, t=1 -> c2."""
    a, b = _hex_a_rgb(c1), _hex_a_rgb(c2)
    return _rgb_a_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


class JarvisUI:
    def __init__(self, ancho=560, alto=680):
        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S.")
        self.root.configure(bg=FONDO)
        self.root.geometry(f"{ancho}x{alto}")
        self.root.minsize(420, 520)

        self.ancho, self.alto = ancho, alto
        self.estado = "dormido"
        self.t = 0.0                 # tiempo de animacion
        self.energia = 0.0           # intensidad actual del pulso (0-1)
        self.energia_obj = 0.0       # a donde tiende la energia
        self.cola = queue.Queue()    # mensajes desde el hilo de Jarvis
        self.cerrado = False

        # --- Lienzo de la esfera ---
        self.canvas = tk.Canvas(self.root, bg=FONDO, highlightthickness=0, height=430)
        self.canvas.pack(fill="both", expand=True)

        # --- Etiqueta de estado ---
        self.lbl_estado = tk.Label(self.root, text="INICIANDO", fg="#3ba6ff", bg=FONDO,
                                   font=("Consolas", 13, "bold"))
        self.lbl_estado.pack(pady=(0, 6))

        # --- Registro de conversacion ---
        marco = tk.Frame(self.root, bg=FONDO)
        marco.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        self.texto = tk.Text(marco, bg="#070b16", fg="#9fd8ff", height=8,
                             font=("Consolas", 10), bd=0, wrap="word",
                             insertbackground="#9fd8ff", padx=12, pady=10)
        self.texto.pack(fill="both", expand=True)
        self.texto.tag_config("tu", foreground="#7fffd4")
        self.texto.tag_config("jarvis", foreground="#5fb8ff")
        self.texto.tag_config("sys", foreground="#5a6a85")
        self.texto.config(state="disabled")

        self.root.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.root.after(16, self._animar)
        self.root.after(50, self._procesar_cola)

    # ---------------- API publica (llamable desde otro hilo) ----------------

    def set_estado(self, estado):
        self.cola.put(("estado", estado))

    def log(self, quien, mensaje):
        """quien: 'tu' | 'jarvis' | 'sys'"""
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
                    self.energia_obj = {"dormido": 0.12, "escuchando": 0.55,
                                        "pensando": 0.75, "hablando": 1.0}.get(dato, 0.2)
                    self.lbl_estado.config(text=ETIQUETAS.get(dato, dato.upper()),
                                           fg=COLORES.get(dato, "#3ba6ff"))
                elif tipo == "log":
                    quien, msg = dato
                    prefijo = {"tu": "TU      > ", "jarvis": "JARVIS  > ", "sys": "SISTEMA > "}[quien]
                    self.texto.config(state="normal")
                    self.texto.insert("end", prefijo + msg + "\n\n", quien)
                    self.texto.see("end")
                    self.texto.config(state="disabled")
                elif tipo == "cerrar":
                    self._cerrar()
                    return
        except queue.Empty:
            pass
        if not self.cerrado:
            self.root.after(50, self._procesar_cola)

    def _animar(self):
        if self.cerrado:
            return
        self.t += 0.045
        # La energia se acerca suavemente a su objetivo
        self.energia += (self.energia_obj - self.energia) * 0.12

        c = self.canvas
        c.delete("all")
        W = c.winfo_width() or self.ancho
        H = c.winfo_height() or 430
        cx, cy = W / 2, H / 2
        base = min(W, H) * 0.17
        color = COLORES.get(self.estado, "#1e5fff")

        # Pulso: latido lento + vibracion segun energia
        pulso = math.sin(self.t * 2.2) * 0.05 + math.sin(self.t * 5.7) * 0.03 * self.energia
        vibra = random.uniform(-1, 1) * 3 * self.energia
        r = base * (1 + pulso) + vibra

        # --- Resplandor exterior (circulos concentricos degradados) ---
        capas = 26
        r_max = r * (2.5 + self.energia * 0.9)
        for i in range(capas, 0, -1):
            f = i / capas
            rr = r + (r_max - r) * f
            col = mezclar(color, FONDO, 1 - (1 - f) ** 2.6 * (0.35 + 0.65 * self.energia))
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=col, outline="")

        # --- Nucleo brillante ---
        for i in range(14, 0, -1):
            f = i / 14
            rr = r * f
            col = mezclar("#ffffff", color, f ** 0.6)
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=col, outline="")

        # --- Anillos HUD giratorios ---
        for k, (mult, vel, ext) in enumerate([(1.7, 1.0, 110), (2.05, -0.65, 80), (2.45, 0.42, 150)]):
            ra = base * mult
            ini = math.degrees(self.t * vel * (1 + self.energia)) % 360
            grosor = 2 if k else 3
            c.create_arc(cx - ra, cy - ra, cx + ra, cy + ra, start=ini, extent=ext,
                         style="arc", outline=mezclar(color, FONDO, 0.35), width=grosor)
            c.create_arc(cx - ra, cy - ra, cx + ra, cy + ra, start=ini + 180, extent=ext * 0.6,
                         style="arc", outline=mezclar(color, FONDO, 0.55), width=grosor)

        # --- Ondas expansivas cuando escucha o habla ---
        if self.energia > 0.4:
            for j in range(3):
                fase = (self.t * 0.6 + j / 3.0) % 1.0
                ro = base * (1.5 + fase * 2.2)
                op = (1 - fase) * self.energia
                if op > 0.04:
                    c.create_oval(cx - ro, cy - ro, cx + ro, cy + ro, outline=mezclar(color, FONDO, 1 - op),
                                  width=2)

        # --- Marcas de tics alrededor (detalle HUD) ---
        rt = base * 2.9
        for a in range(0, 360, 15):
            ang = math.radians(a + math.degrees(self.t * 0.25))
            x1, y1 = cx + math.cos(ang) * rt, cy + math.sin(ang) * rt
            largo = 10 if a % 45 == 0 else 5
            x2, y2 = cx + math.cos(ang) * (rt + largo), cy + math.sin(ang) * (rt + largo)
            c.create_line(x1, y1, x2, y2, fill=mezclar(color, FONDO, 0.55), width=1)

        self.root.after(16, self._animar)
