# 🤖 JARVIS — Asistente personal por voz

Un asistente estilo Iron Man: te escucha, piensa con IA y te responde con voz.
Puede abrir programas, buscar en internet, decirte el clima, la hora y controlar tu música.

## 📦 Instalación (una sola vez)

### 1. Instalá Python
Descargá Python 3.10+ desde https://www.python.org/downloads/
⚠️ En el instalador, marcá la casilla **"Add Python to PATH"**.

### 2. Instalá Jarvis
Doble clic en **`INSTALAR.bat`** y esperá a que diga *LISTO*.

### 3. Pegá tus claves
Abrí la carpeta **`PEGA AQUI TUS CLAVES`**. Cada archivo explica sus pasos:

| Archivo | Para qué |
|---------|----------|
| `1 - AQUI VA TU API DE CLAUDE.txt` | El cerebro (obligatorio) |
| `2 - AQUI VA LA VOZ.txt` | La voz de Jarvis ya viene elegida; solo pegá tu clave de Fish Audio (sin ella usa la de Windows) |
| `3 - TUS DATOS.txt` | Cómo te llama y de qué ciudad te da el clima (opcional) |

⚠️ No compartas ni subas esos archivos con tus claves puestas.

## ▶️ Usar Jarvis

Doble clic en **`JARVIS`** (el del círculo azul). Abre la interfaz directo, sin ventana negra.

- La primera vez, Windows puede decir *"Windows protegió su PC"* porque el programa no está firmado: tocá **Más información** → **Ejecutar de todas formas**. Su código está en `lanzador/JARVIS.cs`.
- Si algo falla, abrí **`MARK 3 (con consola).bat`** para ver el error.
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

Escribe tu nombre y ciudad en el archivo 3 de `PEGA AQUI TUS CLAVES`.
Solo funciona en Windows.
