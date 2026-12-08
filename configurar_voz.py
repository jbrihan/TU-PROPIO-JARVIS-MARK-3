"""
Configurador de voz de Jarvis.

Te pide la API Key y el Voice ID, y los guarda en el archivo .env
sin que tengas que editarlo a mano.

Ejecutar: doble clic en "CONFIGURAR VOZ.bat"
"""
import os
import re

RUTA_ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


def leer_env():
    if not os.path.exists(RUTA_ENV):
        return []
    with open(RUTA_ENV, "r", encoding="utf-8") as f:
        return f.read().splitlines()


def guardar(clave, valor):
    """Actualiza (o agrega) una variable en el .env, respetando el resto."""
    lineas = leer_env()
    patron = re.compile(rf"^\s*{re.escape(clave)}\s*=")
    encontrada = False
    for i, linea in enumerate(lineas):
        if patron.match(linea):
            lineas[i] = f"{clave}={valor}"
            encontrada = True
            break
    if not encontrada:
        lineas.append(f"{clave}={valor}")
    with open(RUTA_ENV, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


def pedir(texto):
    print(texto)
    v = input("  > ").strip().strip('"').strip("'")
    return v


def main():
    print("=" * 58)
    print("   CONFIGURADOR DE VOZ DE JARVIS")
    print("=" * 58)
    print()
    print("  1 = Fish Audio")
    print("  2 = ElevenLabs")
    print("  3 = Volver a la voz gratis de Windows")
    print()
    op = pedir("Que voz queres usar? (1, 2 o 3)")

    if op == "1":
        print()
        print("--- FISH AUDIO ---")
        print("La API Key esta en: barra lateral > Desarrollador")
        key = pedir("Pega tu API KEY de Fish Audio:")
        print()
        print("El Voice ID esta en la URL de la voz: fish.audio/m/ESTO")
        vid = pedir("Pega el VOICE ID:")

        if not key or not vid:
            print("\n  [!] Faltan datos. No se guardo nada.")
        else:
            guardar("FISH_AUDIO_API_KEY", key)
            guardar("FISH_AUDIO_VOICE_ID", vid)
            # Desactiva ElevenLabs para que no haya conflicto de prioridad
            guardar("ELEVENLABS_API_KEY", "")
            guardar("ELEVENLABS_VOICE_ID", "")
            print("\n  [OK] Fish Audio configurado correctamente.")

    elif op == "2":
        print()
        print("--- ELEVENLABS ---")
        key = pedir("Pega tu API KEY de ElevenLabs:")
        vid = pedir("Pega el VOICE ID:")
        if not key or not vid:
            print("\n  [!] Faltan datos. No se guardo nada.")
        else:
            guardar("ELEVENLABS_API_KEY", key)
            guardar("ELEVENLABS_VOICE_ID", vid)
            guardar("FISH_AUDIO_API_KEY", "")
            guardar("FISH_AUDIO_VOICE_ID", "")
            print("\n  [OK] ElevenLabs configurado correctamente.")

    elif op == "3":
        guardar("FISH_AUDIO_API_KEY", "")
        guardar("FISH_AUDIO_VOICE_ID", "")
        guardar("ELEVENLABS_API_KEY", "")
        guardar("ELEVENLABS_VOICE_ID", "")
        print("\n  [OK] Volviste a la voz gratis de Windows.")

    else:
        print("\n  [!] Opcion no valida. No se cambio nada.")
        return

    # --- Prueba de la voz configurada ---
    print()
    if pedir("Queres probar la voz ahora? (s/n)").lower().startswith("s"):
        print("\n  Probando... (puede tardar unos segundos)")
        from dotenv import load_dotenv
        load_dotenv(RUTA_ENV, override=True)
        try:
            from voice import Voice
            v = Voice()
            v.say("Sistemas en linea. A sus ordenes, senor.")
            print("\n  [OK] Si escuchaste la voz, quedo lista.")
        except Exception as e:
            print(f"\n  [ERROR] {e}")
            print("  Revisa que la API Key y el Voice ID sean correctos.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[ERROR] {e}")
    print()
    input("Presiona ENTER para cerrar...")
