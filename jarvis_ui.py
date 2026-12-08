"""
JARVIS con INTERFAZ GRAFICA (la esfera azul).

Igual que jarvis.py pero con la ventana animada. La logica de voz corre en
un hilo aparte para que la esfera nunca se congele.

Ejecutar:  doble clic en "INICIAR JARVIS (esfera).bat"  (o: python jarvis_ui.py)
"""
import time
import threading
from dotenv import load_dotenv
load_dotenv()
import config  # noqa: F401  (carga las claves pegadas en los .txt)

# Interfaz a usar: "hud" = panel MARK 3 completo | "esfera" = solo la esfera
INTERFAZ = "hud"

from ui_hud import JarvisHUD
from ui3d import JarvisUI3D
from ears import Ears
from voice import Voice
from jarvis import (
    detectar_activacion, crear_cerebro,
    REQUIERE_ACTIVACION, MODO_CONVERSACION_SEG, DESPEDIDAS,
)


def bucle_jarvis(ui: JarvisUI3D):
    """Toda la logica de Jarvis, corriendo en segundo plano."""
    try:
        ui.set_estado("pensando")
        ui.log("sys", "Inicializando sistemas...")

        voz = Voice()
        cerebro, modo = crear_cerebro()
        oidos = Ears()

        detalle_voz = {
            "fish": f"Fish Audio (voz {getattr(voz, 'fish_voice', '')[:8]}...)",
            "elevenlabs": "ElevenLabs",
            "windows": "Voz gratis de Windows",
        }.get(voz.mode, voz.mode)
        ui.log("sys", f"Voz: {detalle_voz}")
        ui.log("sys", f"Cerebro: modo {modo}. Microfono calibrado.")
        if REQUIERE_ACTIVACION:
            ui.log("sys", "Deci 'Jarvis' para activarme. Luego podes seguir "
                          f"hablando {MODO_CONVERSACION_SEG}s sin repetirlo.")
        else:
            ui.log("sys", "Modo siempre activo: no hace falta decir 'Jarvis'.")

        ui.set_estado("hablando")
        voz.say("Sistemas en linea. A sus ordenes, senor."
                if modo == "inteligente" else
                "Sistemas en linea, en modo basico. A sus ordenes, senor.")

        conversacion_hasta = 0.0

        while not ui.cerrado:
            ui.set_estado("escuchando")
            texto = oidos.listen()
            if ui.cerrado:
                break
            if not texto:
                continue

            ui.log("tu", texto)
            texto_min = texto.lower()

            if any(d in texto_min for d in DESPEDIDAS):
                ui.set_estado("hablando")
                voz.say("Hasta pronto, senor.")
                break

            en_conversacion = time.time() < conversacion_hasta

            if not REQUIERE_ACTIVACION:
                pedido = texto.strip()
            elif en_conversacion:
                activado, resto = detectar_activacion(texto)
                pedido = resto if activado else texto.strip()
            else:
                activado, resto = detectar_activacion(texto)
                if not activado:
                    ui.log("sys", "(ignorado: falta decir 'Jarvis')")
                    continue
                pedido = resto

            if not pedido:
                ui.set_estado("hablando")
                voz.say("Si, senor?")
                conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
                continue

            try:
                ui.set_estado("pensando")
                respuesta = cerebro.pensar(pedido)
                ui.log("jarvis", respuesta)
                ui.set_estado("hablando")
                voz.say(respuesta)
                conversacion_hasta = time.time() + MODO_CONVERSACION_SEG
            except Exception as e:
                ui.log("sys", f"Error: {e}")
                ui.set_estado("hablando")
                voz.say("Disculpe senor, tuve un problema al procesar eso.")

    except Exception as e:
        ui.log("sys", f"Error fatal: {e}")
    finally:
        ui.set_estado("dormido")
        time.sleep(0.6)
        ui.cerrar()


def main():
    if INTERFAZ == "hud":
        ui = JarvisHUD(pantalla_completa=True)
    else:
        ui = JarvisUI3D(pantalla_completa=True)
    hilo = threading.Thread(target=bucle_jarvis, args=(ui,), daemon=True)
    hilo.start()
    ui.run()   # la ventana corre en el hilo principal (lo exige tkinter)


if __name__ == "__main__":
    main()
