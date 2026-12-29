@echo off
title Instalador de JARVIS MARK 3
cd /d "%~dp0"
color 0B

if not exist requirements.txt goto sin_extraer
python --version >nul 2>&1
if errorlevel 1 goto sin_python

echo.
echo  Instalando JARVIS... puede tardar unos minutos. No cierres esta ventana.
echo.
python -m pip install -r requirements.txt
if errorlevel 1 goto fallo

echo.
echo  LISTO. Jarvis quedo instalado.
echo.
echo  Ahora pega tus claves en la carpeta que se va a abrir
echo  y despues abre JARVIS (el del circulo azul).
echo.
start "" "PEGA AQUI TUS CLAVES"
goto fin

:sin_extraer
echo.
echo  Primero extrae el ZIP: clic derecho sobre el ZIP y "Extraer todo".
echo  Despues abre INSTALAR.bat desde la carpeta extraida.
goto fin

:sin_python
echo.
echo  Falta Python. Se va a abrir la pagina de descarga.
echo  Instalalo (si ves "Add Python to PATH", marcalo)
echo  y despues vuelve a abrir INSTALAR.bat.
start "" "https://www.python.org/downloads/"
goto fin

:fallo
echo.
echo  Algo fallo. Revisa tu internet y vuelve a abrir INSTALAR.bat.
echo  Si sigue igual, copia el error que aparece arriba y pide ayuda.

:fin
echo.
pause
