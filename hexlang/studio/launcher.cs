// Собирает Hexlang Studio в один exe: поднимает сервер и открывает окно.
// Запуск: powershell -File hexlang\studio\build_studio.ps1

using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Windows.Forms;

internal static class HexlangStudioLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        string root = args.Length > 0
            ? Path.GetFullPath(args[0])
            : Directory.GetCurrentDirectory();

        string studioDir = Path.Combine(root, "hexlang", "studio");
        string indexHtml = Path.Combine(studioDir, "index.html");
        if (!File.Exists(indexHtml))
        {
            MessageBox.Show(
                "Не найден " + indexHtml + "\n\nПересоберите: powershell -File hexlang\\studio\\build_studio.ps1",
                "Hexlang Studio", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }

        int port = FreePort();
        string url = "http://127.0.0.1:" + port + "/studio/index.html";

        Process server;
        string serverError;
        server = StartServer(root, port, out serverError);
        if (server == null)
        {
            MessageBox.Show(
                "Не удалось запустить сервер hexlang.\n\n" + serverError +
                "\n\nПроверьте, что Python доступен в PATH.",
                "Hexlang Studio", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 3;
        }

        WaitForPort(port, 10000);

        string browser = FindBrowser();
        Process app = null;
        try
        {
            if (browser != null)
            {
                var info = new ProcessStartInfo(browser);
                info.Arguments = "--app=\"" + url + "\" --window-size=1600,980";
                info.UseShellExecute = false;
                app = Process.Start(info);
            }
            else
            {
                var info = new ProcessStartInfo(url);
                info.UseShellExecute = true;
                app = Process.Start(info);
            }
        }
        catch (Exception exc)
        {
            MessageBox.Show("Не удалось открыть окно: " + exc.Message,
                "Hexlang Studio", MessageBoxButtons.OK, MessageBoxIcon.Error);
            Kill(server);
            return 4;
        }

        if (app != null)
        {
            app.WaitForExit();
        }
        else
        {
            server.WaitForExit();
        }

        Kill(server);
        return 0;
    }

    private static int FreePort()
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        listener.Stop();
        return port;
    }

    private static Process StartServer(string root, int port, out string error)
    {
        error = "";
        string python = FindPython();
        if (python == null)
        {
            error = "python.exe не найден.";
            return null;
        }
        var info = new ProcessStartInfo(python);
        info.Arguments =
            "-m hexlang editor --port " + port +
            " --studio";
        info.WorkingDirectory = root;
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.RedirectStandardError = false;
        info.RedirectStandardOutput = false;
        try
        {
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        }
        catch
        {
            // EnvironmentVariables недоступен — не критично
        }

        try
        {
            return Process.Start(info);
        }
        catch (Exception exc)
        {
            error = exc.Message;
            return null;
        }
    }

    private static string FindPython()
    {
        // Тот же python, что запустил бы `python` в PATH: сначала пробуем
        // PATH, затем распространённое место установки из python.org.
        string path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (string dir in path.Split(Path.PathSeparator))
        {
            if (dir.Length == 0)
            {
                continue;
            }
            string candidate;
            try
            {
                candidate = Path.Combine(dir, "python.exe");
            }
            catch
            {
                continue;
            }
            if (File.Exists(candidate))
            {
                return candidate;
            }
        }
        string local = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Programs", "Python", "Python313", "python.exe");
        if (File.Exists(local))
        {
            return local;
        }
        return "python.exe";
    }

    private static string FindBrowser()
    {
        string[] candidates =
        {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                "Microsoft", "Edge", "Application", "msedge.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                "Microsoft", "Edge", "Application", "msedge.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                "Google", "Chrome", "Application", "chrome.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                "Google", "Chrome", "Application", "chrome.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Google", "Chrome", "Application", "chrome.exe"),
        };
        foreach (string candidate in candidates)
        {
            if (File.Exists(candidate))
            {
                return candidate;
            }
        }
        return null;
    }

    private static void WaitForPort(int port, int timeoutMs)
    {
        var deadline = DateTime.UtcNow.AddMilliseconds(timeoutMs);
        while (DateTime.UtcNow < deadline)
        {
            try
            {
                using (var client = new TcpClient())
                {
                    var task = client.ConnectAsync(IPAddress.Loopback, port);
                    if (task.Wait(250) && client.Connected)
                    {
                        return;
                    }
                }
            }
            catch
            {
                // сервер ещё стартует
            }
            Thread.Sleep(150);
        }
    }

    private static void Kill(Process process)
    {
        try
        {
            if (process != null && !process.HasExited)
            {
                process.Kill();
            }
        }
        catch
        {
            // уже завершён
        }
    }
}
