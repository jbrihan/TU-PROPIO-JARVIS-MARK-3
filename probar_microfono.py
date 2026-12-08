"""
Diagnostico del microfono de MARK 3.

Mide el ruido de fondo y el nivel real de tu voz, calcula el umbral correcto
y lo guarda en el .env. Sirve cuando MARK 3 no reacciona a lo que decis.

Ejecutar: doble clic en "PROBAR MICROFONO.bat"
"""
import os
import re
import sys
import time

import numpy as np
import sounddevice as sd
import speech_recognition as sr

RUTA_ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
SR = 16000


def rms(x):
    return float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))


def grabar(segundos, mostrar=False):
    """Graba y devuelve (muestras, rms, pico). Si mostrar, dibuja una barra."""
    bloque = int(0.1 * SR)
    trozos, picos = [], []
    with sd.InputStream(samplerate=SR, channels=1, dtype="int16",
                        blocksize=bloque) as s:
        for _ in range(int(segundos / 0.1)):
            b, _o = s.read(bloque)
            m = b[:, 0]
            trozos.append(m.copy())
            r = rms(m)
            picos.append(r)
            if mostrar:
                barras = int(min(40, r / 25))
                print(f"\r   [{'#' * barras}{'.' * (40 - barras)}] {r:6.0f}",
                      end="", flush=True)
    if mostrar:
        print()
    datos = np.concatenate(trozos)
    return datos, rms(datos), max(picos)


def guardar_env(clave, valor):
    lineas = []
    if os.path.exists(RUTA_ENV):
        with open(RUTA_ENV, "r", encoding="utf-8") as f:
            lineas = f.read().splitlines()
    patron = re.compile(rf"^\s*{re.escape(clave)}\s*=")
    for i, l in enumerate(lineas):
        if patron.match(l):
            lineas[i] = f"{clave}={valor}"
            break
    else:
        lineas.append(f"{clave}={valor}")
    with open(RUTA_ENV, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


def main():
    print("=" * 58)
    print("   DIAGNOSTICO DEL MICROFONO - MARK 3")
    print("=" * 58)
    print()

    try:
        d = sd.query_devices(kind="input")
        print(f"  Microfono: {d['name']}")
    except Exception as e:
        print(f"  [!] No encuentro microfono: {e}")
        return
    print()

    # --- 1. Ambiente ---
    print("  PASO 1 de 2: silencio, por favor (3 segundos)...")
    input("  Presiona ENTER y quedate callado: ")
    _, ruido, pico_ruido = grabar(3, mostrar=True)
    print(f"  -> ruido de fondo: rms={ruido:.0f}  pico={pico_ruido:.0f}")
    print()

    # --- 2. Voz ---
    print("  PASO 2 de 2: habla normal, como le hablarias a MARK 3.")
    print('  Deci por ejemplo: "Mark tres, que hora es"')
    input("  Presiona ENTER y empeza a hablar: ")
    datos, voz, pico_voz = grabar(5, mostrar=True)
    print(f"  -> tu voz: rms={voz:.0f}  pico={pico_voz:.0f}")
    print()

    # --- Diagnostico ---
    print("-" * 58)
    if pico_voz < ruido * 2:
        print("  [!] Tu voz casi no se distingue del ruido de fondo.")
        print("      Revisa que el microfono no este silenciado y que estes")
        print("      usando el auricular correcto en Windows.")
        print()
        input("  Presiona ENTER para cerrar...")
        return

    umbral = max(ruido * 4.0, pico_ruido * 1.3, min(pico_voz * 0.35, 400))
    print(f"  Umbral recomendado para vos: {umbral:.0f}")
    print(f"  (tu voz llega a {pico_voz:.0f}, el ambiente a {pico_ruido:.0f})")
    print()

    # --- Prueba de reconocimiento ---
    print("  Probando el reconocimiento con lo que acabas de decir...")
    try:
        audio = sr.AudioData(datos.tobytes(), SR, 2)
        texto = sr.Recognizer().recognize_google(audio, language="es-ES")
        print(f"  -> Se entendio: \"{texto}\"")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from jarvis import detectar_activacion
        activo, resto = detectar_activacion(texto.lower())
        if activo:
            print(f"  -> ACTIVACION DETECTADA. Pedido: \"{resto}\"")
        else:
            print("  -> No dijiste la palabra de activacion")
            print('     (deci "Mark tres" o "Jarvis" al principio)')
    except sr.UnknownValueError:
        print("  -> No se entendio lo que dijiste (habla mas claro o mas cerca)")
    except Exception as e:
        print(f"  -> Error de reconocimiento: {e}")

    print()
    print("-" * 58)
    r = input("  Guardar este umbral para MARK 3? (s/n): ").strip().lower()
    if r.startswith("s"):
        guardar_env("UMBRAL_VOZ", f"{umbral:.0f}")
        print("  [OK] Guardado. Cerra y volve a abrir MARK 3.")
    else:
        print("  No se guardo nada.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n  [ERROR] {e}")
    print()
    input("  Presiona ENTER para cerrar...")
