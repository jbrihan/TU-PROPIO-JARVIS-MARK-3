// Código de JARVIS.exe: abre la interfaz (jarvis_web.py) sin ventana de CMD.
//
// Para volver a crear el .exe, desde la carpeta de Jarvis:
//   C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /codepage:65001
//     /target:winexe /win32icon:mark1.ico /r:System.Windows.Forms.dll
//     /out:JARVIS.exe lanzador\JARVIS.cs

using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("JARVIS")]
[assembly: AssemblyProduct("JARVIS MARK 3")]
[assembly: AssemblyVersion("3.0.0.0")]

static class Lanzador
{
    // Lo que tiene que estar instalado (ver requirements.txt)
    const string Revision =
        "import sys, importlib.util as u; print(sys.executable); " +
        "m = 'anthropic speech_recognition sounddevice numpy win32com dotenv requests psutil PIL cv2 webview'; " +
        "sys.exit(2 if any(u.find_spec(x) is None for x in m.split()) else 0)";

    [STAThread]
    static void Main()
    {
        string carpeta = Path.GetDirectoryName(Application.ExecutablePath);
        if (!File.Exists(Path.Combine(carpeta, "jarvis_web.py")))
        {
            Avisar("Primero extrae el ZIP: clic derecho sobre el ZIP y \"Extraer todo\".\n\n" +
                   "JARVIS.exe tiene que estar junto a los demás archivos de Jarvis.");
            return;
        }

        string python;
        int codigo = RevisarPython(carpeta, out python);
        if (codigo == 2)
        {
            OfrecerInstalar(carpeta, "Falta instalar lo que JARVIS necesita.");
            return;
        }
        if (codigo != 0 || python.Length == 0)
        {
            OfrecerInstalar(carpeta, "No se encontró Python en esta computadora.");
            return;
        }

        // pythonw es Python sin consola
        string sinConsola = Path.Combine(Path.GetDirectoryName(python), "pythonw.exe");
        if (!File.Exists(sinConsola)) sinConsola = "pythonw";

        try
        {
            ProcessStartInfo info = new ProcessStartInfo(sinConsola, "jarvis_web.py");
            info.WorkingDirectory = carpeta;
            info.UseShellExecute = false;
            Process jarvis = Process.Start(info);

            // Si se muere con error antes de mostrar la ventana, avisar en vez de
            // no hacer nada. Una vez que la ventana salió, el lanzador ya terminó.
            for (int i = 0; i < 100; i++)
            {
                if (jarvis.WaitForExit(200))
                {
                    if (jarvis.ExitCode != 0) AvisarFallo();
                    return;
                }
                jarvis.Refresh();
                if (jarvis.MainWindowHandle != IntPtr.Zero) return;
            }
        }
        catch (Exception)
        {
            AvisarFallo();
        }
    }

    static int RevisarPython(string carpeta, out string python)
    {
        python = "";
        try
        {
            ProcessStartInfo info = new ProcessStartInfo("python", "-c \"" + Revision + "\"");
            info.WorkingDirectory = carpeta;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.RedirectStandardOutput = true;
            info.StandardOutputEncoding = Encoding.UTF8;
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

            using (Process p = Process.Start(info))
            {
                python = p.StandardOutput.ReadToEnd().Trim();
                p.WaitForExit();
                return p.ExitCode;
            }
        }
        catch (Exception)
        {
            return -1;
        }
    }

    static void OfrecerInstalar(string carpeta, string motivo)
    {
        DialogResult respuesta = MessageBox.Show(
            motivo + "\n\n¿Abrir el instalador ahora? Cuando diga LISTO, vuelve a abrir JARVIS.",
            "JARVIS", MessageBoxButtons.YesNo, MessageBoxIcon.Information);
        if (respuesta != DialogResult.Yes) return;

        string instalador = Path.Combine(carpeta, "INSTALAR.bat");
        if (File.Exists(instalador)) Process.Start(instalador);
        else Avisar("No se encontró INSTALAR.bat. Descarga de nuevo el proyecto.");
    }

    static void AvisarFallo()
    {
        Avisar("JARVIS no pudo abrir.\n\nAbre \"MARK 3 (con consola).bat\" para ver el error.");
    }

    static void Avisar(string texto)
    {
        MessageBox.Show(texto, "JARVIS", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }
}
