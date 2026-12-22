using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Threading;

namespace SignalCopilotLauncher
{
    internal static class Program
    {
        private static Process _serverProcess;
        private static readonly object _lock = new object();

        private static bool IsServerHealthy(string healthUrl)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(healthUrl);
                req.Method = "GET";
                req.Timeout = 800;
                req.ReadWriteTimeout = 800;
                req.Proxy = null;
                using (var resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch
            {
                return false;
            }
        }

        private static void OpenBrowser(string url)
        {
            try
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
            catch (Exception ex)
            {
                Console.ForegroundColor = ConsoleColor.Yellow;
                Console.WriteLine("No se pudo abrir el navegador automáticamente: " + ex.Message);
                Console.WriteLine("Abre manualmente: " + url);
                Console.ResetColor();
            }
        }

        private static List<string> GetLanIpv4Addresses()
        {
            var ips = new List<string>();
            try
            {
                foreach (var ni in NetworkInterface.GetAllNetworkInterfaces())
                {
                    if (ni.OperationalStatus != OperationalStatus.Up)
                        continue;
                    if (ni.NetworkInterfaceType == NetworkInterfaceType.Loopback)
                        continue;
                    var props = ni.GetIPProperties();
                    foreach (var ua in props.UnicastAddresses)
                    {
                        if (ua.Address.AddressFamily != AddressFamily.InterNetwork)
                            continue;
                        var ip = ua.Address.ToString();
                        if (ip.StartsWith("127.") || ip.StartsWith("169.254."))
                            continue;
                        if (!ips.Contains(ip))
                            ips.Add(ip);
                    }
                }
            }
            catch
            {
                // Best effort LAN IP discovery
            }
            return ips;
        }

        private static void StopServer()
        {
            lock (_lock)
            {
                if (_serverProcess == null)
                    return;
                try
                {
                    if (!_serverProcess.HasExited)
                    {
                        _serverProcess.Kill();
                        _serverProcess.WaitForExit(3000);
                    }
                }
                catch
                {
                    // Process already exited
                }
            }
        }

        private static int Main(string[] args)
        {
            Console.Title = "SignalCopilot — PLC Commissioning & I/O Check";

            int port = 8000;
            bool noBrowser = false;

            var envPort = Environment.GetEnvironmentVariable("SIGNALCOPILOT_PORT");
            int parsedEnv;
            if (!string.IsNullOrEmpty(envPort) && int.TryParse(envPort, out parsedEnv) && parsedEnv > 0 && parsedEnv < 65536)
            {
                port = parsedEnv;
            }

            for (int i = 0; i < args.Length; i++)
            {
                if (string.Equals(args[i], "--no-browser", StringComparison.OrdinalIgnoreCase))
                {
                    noBrowser = true;
                }
                else if (string.Equals(args[i], "--port", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    int p;
                    if (int.TryParse(args[i + 1], out p) && p > 0 && p < 65536)
                    {
                        port = p;
                        i++;
                    }
                }
            }

            string rootDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            string backendDir = Path.Combine(rootDir, "backend");
            string frontendDir = Path.Combine(rootDir, "frontend");
            string pythonExe = Path.Combine(backendDir, ".venv", "Scripts", "python.exe");
            string distIndex = Path.Combine(frontendDir, "dist", "index.html");

            string localUrl = "http://127.0.0.1:" + port;
            string healthUrl = localUrl + "/api/health";

            if (IsServerHealthy(healthUrl))
            {
                Console.ForegroundColor = ConsoleColor.Green;
                Console.WriteLine("SignalCopilot ya está en ejecución en " + localUrl + ". Abriendo navegador...");
                Console.ResetColor();
                if (!noBrowser)
                {
                    OpenBrowser(localUrl);
                }
                Thread.Sleep(1500);
                return 0;
            }

            if (!File.Exists(pythonExe))
            {
                Console.ForegroundColor = ConsoleColor.Red;
                Console.WriteLine("No se encontró el entorno virtual de Python en:");
                Console.WriteLine("  " + pythonExe);
                Console.ResetColor();
                Console.WriteLine();
                Console.WriteLine("Asegúrate de mantener SignalCopilot.exe en la raíz del proyecto (junto a backend\\ y frontend\\)");
                Console.WriteLine("o crea el entorno virtual según el README.md.");
                if (!noBrowser)
                {
                    Console.WriteLine("Pulsa Enter para cerrar...");
                    Console.ReadLine();
                }
                return 1;
            }

            if (!File.Exists(distIndex))
            {
                Console.ForegroundColor = ConsoleColor.Yellow;
                Console.WriteLine("Compilando frontend por primera vez (npm run build)...");
                Console.ResetColor();
                try
                {
                    var buildInfo = new ProcessStartInfo("cmd.exe", "/c npm run build")
                    {
                        WorkingDirectory = frontendDir,
                        UseShellExecute = false
                    };
                    using (var buildProc = Process.Start(buildInfo))
                    {
                        if (buildProc != null)
                        {
                            buildProc.WaitForExit();
                            if (buildProc.ExitCode != 0)
                            {
                                Console.ForegroundColor = ConsoleColor.Red;
                                Console.WriteLine("Error compilando el frontend (código " + buildProc.ExitCode + ").");
                                Console.ResetColor();
                                return buildProc.ExitCode;
                            }
                        }
                    }
                }
                catch (Exception ex)
                {
                    Console.ForegroundColor = ConsoleColor.Red;
                    Console.WriteLine("No se pudo ejecutar npm run build: " + ex.Message);
                    Console.ResetColor();
                    return 1;
                }
            }

            Console.WriteLine();
            Console.ForegroundColor = ConsoleColor.Cyan;
            Console.WriteLine("===============================================");
            Console.WriteLine("  SignalCopilot — PLC Commissioning & I/O Check");
            Console.WriteLine("===============================================");
            Console.ResetColor();
            Console.ForegroundColor = ConsoleColor.Green;
            Console.WriteLine("Local:   " + localUrl);
            Console.ResetColor();

            foreach (var ip in GetLanIpv4Addresses())
            {
                Console.ForegroundColor = ConsoleColor.Yellow;
                Console.WriteLine("Wi-Fi:   http://" + ip + ":" + port);
                Console.ResetColor();
            }

            Console.WriteLine();
            Console.WriteLine("Deja esta ventana abierta mientras uses la aplicación (Ctrl+C o cerrar para detener).");
            Console.WriteLine();

            AppDomain.CurrentDomain.ProcessExit += (s, e) => StopServer();
            Console.CancelKeyPress += (s, e) =>
            {
                e.Cancel = false;
                StopServer();
            };

            var startInfo = new ProcessStartInfo(pythonExe, "-m uvicorn app.main:app --host 0.0.0.0 --port " + port)
            {
                WorkingDirectory = backendDir,
                UseShellExecute = false
            };

            lock (_lock)
            {
                _serverProcess = Process.Start(startInfo);
            }

            if (_serverProcess == null)
            {
                Console.ForegroundColor = ConsoleColor.Red;
                Console.WriteLine("No se pudo iniciar el servidor backend.");
                Console.ResetColor();
                return 1;
            }

            if (!noBrowser)
            {
                var browserThread = new Thread(() =>
                {
                    var deadline = DateTime.UtcNow.AddSeconds(25);
                    while (DateTime.UtcNow < deadline)
                    {
                        try
                        {
                            if (_serverProcess.HasExited)
                                return;
                        }
                        catch
                        {
                            return;
                        }
                        if (IsServerHealthy(healthUrl))
                        {
                            OpenBrowser(localUrl);
                            return;
                        }
                        Thread.Sleep(300);
                    }
                })
                {
                    IsBackground = true
                };
                browserThread.Start();
            }

            _serverProcess.WaitForExit();
            return _serverProcess.ExitCode;
        }
    }
}
