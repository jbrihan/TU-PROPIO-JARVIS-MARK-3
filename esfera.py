"""
Motor de render de la esfera 3D (reutilizable).

Calcula una vez la geometria (normales, mascara, halo) y luego solo actualiza
el plasma y el brillo en cada cuadro. Devuelve un tk.PhotoImage listo para usar.
"""
import math
import tkinter as tk

import numpy as np

AZUL = np.array([70, 165, 255], dtype=np.float32)


class RenderEsfera:
    def __init__(self, radio, factor_lienzo=3.0):
        self.R = int(radio)
        self.S = int(self.R * factor_lienzo)
        S, R = self.S, self.R

        ejes = np.arange(S, dtype=np.float32) - (S - 1) / 2.0
        X, Y = np.meshgrid(ejes, ejes)
        r_norm = np.sqrt(X * X + Y * Y) / R

        self.mask = r_norm <= 1.0
        nx = (X / R)[self.mask]
        ny = (Y / R)[self.mask]
        nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
        self.nx, self.ny, self.nz = nx, ny, nz

        luz = np.array([-0.45, -0.6, 0.66], dtype=np.float32)
        luz /= np.linalg.norm(luz)
        self.difusa = np.clip(nx * luz[0] + ny * luz[1] + nz * luz[2], 0, 1)
        self.fresnel = (1.0 - nz) ** 3.2

        fuera = np.clip(r_norm - 1.0, 0, None)
        halo = np.exp(-fuera * 4.2).astype(np.float32)
        # El halo debe llegar EXACTAMENTE a cero en el borde del lienzo. Si no,
        # al componer la esfera sobre otro fondo se ve el rectangulo del lienzo.
        borde = (self.S / 2.0) / self.R
        ventana = np.clip((borde - r_norm) / (borde - 1.0), 0.0, 1.0) ** 2
        self.halo = (halo * ventana).astype(np.float32)
        self.halo[self.mask] = 0.0

        self.buffer = np.zeros((S, S, 3), dtype=np.float32)
        self.cabecera = f"P6 {S} {S} 255 ".encode()

    def render_en(self, destino, ox, oy, t, brillo):
        """Compone la esfera dentro de otro buffer numpy, en la posicion (ox, oy).

        Suma en vez de reemplazar, para que se funda con lo que ya haya dibujado.
        """
        self._calcular(t, brillo)
        S = self.S
        destino[oy:oy + S, ox:ox + S] += self.buffer

    def _calcular(self, t, brillo):
        nx, ny, nz = self.nx, self.ny, self.nz
        ca, sa = math.cos(t * 0.45), math.sin(t * 0.45)
        rx = nx * ca + nz * sa
        rz = -nx * sa + nz * ca

        plasma = (np.sin(rx * 5.0 + t * 1.7)
                  + np.sin(ny * 6.2 - t * 1.1)
                  + np.sin((rx + ny + rz) * 4.1 + t * 2.3)
                  + np.sin(rz * 7.5 - t * 0.8))
        plasma = ((plasma + 4.0) / 8.0) ** 2.0

        pulso = 1.0 + 0.06 * math.sin(t * 2.4) + 0.03 * math.sin(t * 5.1)
        cuerpo = (0.16 + self.difusa * 0.34 + plasma * 0.46
                  + self.fresnel * 0.95) * brillo * pulso

        self.buffer[:] = 0.0
        self.buffer += (self.halo * brillo * 0.42 * pulso)[:, :, None] * AZUL
        self.buffer[self.mask] = cuerpo[:, None] * AZUL

    def render(self, t, brillo):
        """Devuelve la esfera como PhotoImage independiente."""
        self._calcular(t, brillo)
        arr = np.clip(self.buffer, 0, 255).astype(np.uint8)
        return tk.PhotoImage(data=self.cabecera + arr.tobytes(), format="PPM")
