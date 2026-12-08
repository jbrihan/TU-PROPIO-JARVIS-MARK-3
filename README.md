# 🤖 JARVIS — Asistente personal por voz

Un asistente estilo Iron Man: te escucha, piensa con IA y te responde con voz.
Puede abrir programas, buscar en internet, decirte el clima, la hora y controlar tu música.

## 📦 Instalación (una sola vez)

### 1. Instalá Python
Descargá Python 3.10+ desde https://www.python.org/downloads/
⚠️ En el instalador, marcá la casilla **"Add Python to PATH"**.

### 2. Instalá las dependencias
Abrí PowerShell **en esta carpeta** y ejecutá:

```powershell
pip install -r requirements.txt
```

> Si `PyAudio` da error en Windows, probá:
> `pip install pipwin; pipwin install pyaudio`

### 3. Conseguí tu clave de IA (el cerebro)
1. Andá a https://console.anthropic.com/
2. Creá una cuenta y generá una **API key**.
3. Copiá el archivo `.env.example` y renombralo a `.env`.
4. Pegá tu clave en la línea `ANTHROPIC_API_KEY=`.

### 4. (Opcional) La voz británica realista
Por defecto Jarvis usa la voz de Windows (gratis). Para la voz realista estilo Jarvis:
1. Creá cuenta en https://elevenlabs.io/ (tiene plan gratis).
2. Elegí una voz masculina británica y copiá su **Voice ID**.
3. Poné tu `ELEVENLABS_API_KEY` y `ELEVENLABS_VOICE_ID` en el `.env`.
4. Descomentá `elevenlabs` en `requirements.txt` y volvé a correr `pip install -r requirements.txt`.

## ▶️ Usar Jarvis

```powershell
python jarvis.py
```

- Esperá a que diga *"Sistemas en línea"*.
- Deci **"Jarvis, ..."** seguido de tu pedido. Ejemplos:
  - *"Jarvis, ¿qué hora es?"*
  - *"Jarvis, abrí la calculadora"*
  - *"Jarvis, ¿cómo está el clima en Lima?"*
  - *"Jarvis, buscá recetas de pizza"*
  - *"Jarvis, pausá la música"*
- Para apagarlo, deci **"adiós"** o **"apágate"**.

## 🧩 Cómo agregar más poderes

Todo poder nuevo son 3 pasos en `tools.py`:
1. Escribí una función (ej: `def enviar_whatsapp(...)`).
2. Agregala al catálogo `TOOLS` (para que la IA sepa que existe).
3. Registrala en el diccionario `FUNCIONES`.

¡Y listo! El cerebro la usará solo cuando haga falta.

## 🗂️ Estructura

| Archivo | Qué hace |
|---------|----------|
| `jarvis.py` | Programa principal (une todo) |
| `ears.py` | Oídos: micrófono → texto |
| `brain.py` | Cerebro: IA que piensa y decide |
| `voice.py` | Voz: texto → audio |
| `tools.py` | Poderes: las acciones que puede ejecutar |

## ⚙️ Tus datos

Copia `.env.example` como `.env` y completa tu clave, tu nombre y tu ciudad.
La interfaz principal se abre con `python jarvis_web.py` (requiere además `pip install pywebview`).
Solo funciona en Windows.
