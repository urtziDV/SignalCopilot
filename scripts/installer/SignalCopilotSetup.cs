using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace SignalCopilotSetup
{
    public class InstallerForm : Form
    {
        private TextBox _pathBox;
        private CheckBox _chkDesktop;
        private CheckBox _chkStartMenu;
        private CheckBox _chkLaunch;
        private ProgressBar _progress;
        private Label _statusLabel;
        private Button _installBtn;
        private Button _browseBtn;

        private const string Repo = "urtziDV/SignalCopilot";
        private const string AssetName = "SignalCopilot-win64.zip";

        public InstallerForm()
        {
            Text = "Instalador de SignalCopilot";
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            Size = new Size(560, 390);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(15, 23, 42);
            ForeColor = Color.FromArgb(241, 245, 249);
            Font = new Font("Segoe UI", 9.5f);

            var title = new Label
            {
                Text = "SignalCopilot — Instalador para Windows",
                Font = new Font("Segoe UI", 14f, FontStyle.Bold),
                ForeColor = Color.FromArgb(251, 191, 36),
                Location = new Point(22, 18),
                AutoSize = true
            };
            Controls.Add(title);

            var sub = new Label
            {
                Text = "Puesta en marcha de PLCs (Siemens / Omron / Rockwell), I/O Check, ASi, IO-Link y FAT/SAT.\nSe conserva backend\\data\\ si ya existe una instalación previa.",
                ForeColor = Color.FromArgb(148, 163, 184),
                Location = new Point(24, 52),
                Size = new Size(500, 38)
            };
            Controls.Add(sub);

            var pathLbl = new Label
            {
                Text = "Carpeta de instalación:",
                Location = new Point(24, 104),
                AutoSize = true
            };
            Controls.Add(pathLbl);

            string defaultDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "SignalCopilot"
            );
            _pathBox = new TextBox
            {
                Text = defaultDir,
                Location = new Point(24, 128),
                Size = new Size(412, 26),
                BackColor = Color.FromArgb(30, 41, 59),
                ForeColor = Color.White,
                BorderStyle = BorderStyle.FixedSingle
            };
            Controls.Add(_pathBox);

            _browseBtn = new Button
            {
                Text = "Examinar...",
                Location = new Point(444, 127),
                Size = new Size(82, 28),
                BackColor = Color.FromArgb(51, 65, 85),
                ForeColor = Color.White,
                FlatStyle = FlatStyle.Flat
            };
            _browseBtn.Click += (s, e) =>
            {
                using (var dlg = new FolderBrowserDialog())
                {
                    dlg.SelectedPath = _pathBox.Text;
                    if (dlg.ShowDialog() == DialogResult.OK)
                        _pathBox.Text = dlg.SelectedPath;
                }
            };
            Controls.Add(_browseBtn);

            _chkDesktop = new CheckBox
            {
                Text = "Crear acceso directo en el Escritorio",
                Checked = true,
                Location = new Point(24, 168),
                AutoSize = true
            };
            Controls.Add(_chkDesktop);

            _chkStartMenu = new CheckBox
            {
                Text = "Crear acceso directo en el Menú Inicio",
                Checked = true,
                Location = new Point(24, 194),
                AutoSize = true
            };
            Controls.Add(_chkStartMenu);

            _chkLaunch = new CheckBox
            {
                Text = "Iniciar SignalCopilot al terminar",
                Checked = true,
                Location = new Point(24, 220),
                AutoSize = true
            };
            Controls.Add(_chkLaunch);

            _statusLabel = new Label
            {
                Text = "Listo para instalar.",
                ForeColor = Color.FromArgb(125, 211, 252),
                Location = new Point(24, 260),
                Size = new Size(502, 22)
            };
            Controls.Add(_statusLabel);

            _progress = new ProgressBar
            {
                Location = new Point(24, 286),
                Size = new Size(502, 20),
                Minimum = 0,
                Maximum = 100
            };
            Controls.Add(_progress);

            _installBtn = new Button
            {
                Text = "Instalar / Actualizar",
                Location = new Point(362, 316),
                Size = new Size(164, 34),
                BackColor = Color.FromArgb(16, 185, 129),
                ForeColor = Color.FromArgb(2, 6, 23),
                Font = new Font("Segoe UI", 9.5f, FontStyle.Bold),
                FlatStyle = FlatStyle.Flat
            };
            _installBtn.Click += (s, e) => StartInstall();
            Controls.Add(_installBtn);
        }

        private void SetProgress(string msg, int pct)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action(() => SetProgress(msg, pct)));
                return;
            }
            _statusLabel.Text = msg;
            _progress.Value = Math.Max(0, Math.Min(100, pct));
        }

        private void StartInstall()
        {
            string targetDir = _pathBox.Text.Trim();
            if (string.IsNullOrEmpty(targetDir))
            {
                MessageBox.Show("Indica una carpeta de instalación válida.", "SignalCopilot", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            _installBtn.Enabled = false;
            _browseBtn.Enabled = false;
            _pathBox.Enabled = false;

            bool desktop = _chkDesktop.Checked;
            bool startMenu = _chkStartMenu.Checked;
            bool launch = _chkLaunch.Checked;

            var worker = new Thread(() => RunInstall(targetDir, desktop, startMenu, launch)) { IsBackground = true };
            worker.Start();
        }

        private string ResolveZipPackage(out bool isTemp)
        {
            string beside = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, AssetName);
            if (File.Exists(beside))
            {
                isTemp = false;
                return beside;
            }

            ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; // TLS 1.2
            SetProgress("Consultando última versión en GitHub Releases...", 10);
            string apiUrl = "https://api.github.com/repos/" + Repo + "/releases/latest";
            var req = (HttpWebRequest)WebRequest.Create(apiUrl);
            req.UserAgent = "SignalCopilot-Setup";
            req.Accept = "application/vnd.github+json";

            string json;
            using (var resp = (HttpWebResponse)req.GetResponse())
            using (var sr = new StreamReader(resp.GetResponseStream()))
            {
                json = sr.ReadToEnd();
            }

            var ser = new JavaScriptSerializer();
            var data = ser.Deserialize<Dictionary<string, object>>(json);
            string dlUrl = null;
            if (data.ContainsKey("assets"))
            {
                var assets = data["assets"] as System.Collections.ArrayList;
                if (assets != null)
                {
                    foreach (object item in assets)
                    {
                        var a = item as Dictionary<string, object>;
                        if (a == null) continue;
                        string name = a.ContainsKey("name") ? Convert.ToString(a["name"]) : "";
                        if (name.Equals(AssetName, StringComparison.OrdinalIgnoreCase))
                        {
                            dlUrl = Convert.ToString(a["browser_download_url"]);
                            break;
                        }
                    }
                }
            }
            if (string.IsNullOrEmpty(dlUrl) && data.ContainsKey("zipball_url"))
                dlUrl = Convert.ToString(data["zipball_url"]);

            if (string.IsNullOrEmpty(dlUrl))
                throw new Exception("No se encontró el paquete descargable en GitHub Releases.");

            string tempZip = Path.Combine(Path.GetTempPath(), "SignalCopilot-setup-pkg.zip");
            SetProgress("Descargando SignalCopilot desde GitHub...", 20);
            using (var wc = new WebClient())
            {
                wc.Headers.Add("User-Agent", "SignalCopilot-Setup");
                wc.DownloadFile(dlUrl, tempZip);
            }
            isTemp = true;
            return tempZip;
        }

        private static void CopyDirRecursive(string src, string dst)
        {
            Directory.CreateDirectory(dst);
            foreach (var file in Directory.GetFiles(src))
            {
                string destFile = Path.Combine(dst, Path.GetFileName(file));
                File.Copy(file, destFile, true);
            }
            foreach (var dir in Directory.GetDirectories(src))
            {
                string name = Path.GetFileName(dir);
                CopyDirRecursive(dir, Path.Combine(dst, name));
            }
        }

        private static void CreateShortcut(string lnkPath, string targetExe, string workDir)
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            dynamic shell = Activator.CreateInstance(shellType);
            dynamic shortcut = shell.CreateShortcut(lnkPath);
            shortcut.TargetPath = targetExe;
            shortcut.WorkingDirectory = workDir;
            shortcut.IconLocation = targetExe + ",0";
            shortcut.Description = "SignalCopilot — PLC Commissioning & I/O Check";
            shortcut.Save();
        }

        private static void WriteUninstallEntry(string targetDir)
        {
            using (var key = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\SignalCopilot"))
            {
                key.SetValue("DisplayName", "SignalCopilot");
                key.SetValue("Publisher", "urtziDV");
                key.SetValue("InstallLocation", targetDir);
                key.SetValue("DisplayIcon", Path.Combine(targetDir, "SignalCopilot.exe") + ",0");
                key.SetValue("DisplayVersion", "0.1.0");
                key.SetValue("NoModify", 1);
                key.SetValue("NoRepair", 1);
                key.SetValue("UninstallString", "cmd.exe /c rmdir /s /q \"" + targetDir + "\"");
            }
        }

        private void RunInstall(string targetDir, bool desktop, bool startMenu, bool launch)
        {
            string tempZip = null;
            bool isTemp = false;
            string extractDir = Path.Combine(Path.GetTempPath(), "SignalCopilot-extract-" + Guid.NewGuid().ToString("N"));
            try
            {
                tempZip = ResolveZipPackage(out isTemp);

                SetProgress("Extrayendo archivos...", 45);
                ZipFile.ExtractToDirectory(tempZip, extractDir);

                string sourceDir = extractDir;
                if (!Directory.Exists(Path.Combine(sourceDir, "backend", "app")))
                {
                    var subs = Directory.GetDirectories(extractDir);
                    if (subs.Length > 0 && Directory.Exists(Path.Combine(subs[0], "backend", "app")))
                        sourceDir = subs[0];
                }

                SetProgress("Instalando en " + targetDir + " ...", 60);
                Directory.CreateDirectory(targetDir);
                string[] dirs = { @"backend\app", @"backend\samples", @"frontend\dist", "scripts", "docs" };
                foreach (var d in dirs)
                {
                    string s = Path.Combine(sourceDir, d);
                    if (Directory.Exists(s))
                        CopyDirRecursive(s, Path.Combine(targetDir, d));
                }
                string[] files = { @"backend\requirements.txt", @"backend\pyproject.toml", "SignalCopilot.exe", "README.md" };
                foreach (var f in files)
                {
                    string s = Path.Combine(sourceDir, f);
                    if (File.Exists(s))
                    {
                        string dst = Path.Combine(targetDir, f);
                        Directory.CreateDirectory(Path.GetDirectoryName(dst));
                        File.Copy(s, dst, true);
                    }
                }

                string venvPython = Path.Combine(targetDir, "backend", ".venv", "Scripts", "python.exe");
                if (!File.Exists(venvPython))
                {
                    SetProgress("Creando entorno Python (puede tardar 1-2 min)...", 72);
                    var pVenv = Process.Start(new ProcessStartInfo("python", "-m venv backend\\.venv")
                    {
                        WorkingDirectory = targetDir,
                        UseShellExecute = false,
                        CreateNoWindow = true
                    });
                    if (pVenv != null) pVenv.WaitForExit();
                }

                if (File.Exists(venvPython))
                {
                    SetProgress("Instalando dependencias Python y drivers PLC...", 84);
                    var pPip = Process.Start(new ProcessStartInfo(venvPython, "-m pip install --quiet -r backend\\requirements.txt asyncua python-snap7 pycomm3")
                    {
                        WorkingDirectory = targetDir,
                        UseShellExecute = false,
                        CreateNoWindow = true
                    });
                    if (pPip != null) pPip.WaitForExit();
                }

                SetProgress("Creando accesos directos...", 94);
                string exePath = Path.Combine(targetDir, "SignalCopilot.exe");
                if (File.Exists(exePath))
                {
                    if (desktop)
                        CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Desktop), "SignalCopilot.lnk"), exePath, targetDir);
                    if (startMenu)
                        CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "SignalCopilot.lnk"), exePath, targetDir);
                }

                WriteUninstallEntry(targetDir);
                SetProgress("¡Instalación completada!", 100);

                if (launch && File.Exists(exePath))
                {
                    Process.Start(new ProcessStartInfo(exePath) { WorkingDirectory = targetDir, UseShellExecute = true });
                }

                BeginInvoke(new Action(() =>
                {
                    MessageBox.Show("SignalCopilot se ha instalado correctamente en:\n" + targetDir, "Instalación completada", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    Close();
                }));
            }
            catch (Exception ex)
            {
                SetProgress("Error: " + ex.Message, 0);
                BeginInvoke(new Action(() =>
                {
                    MessageBox.Show("Error durante la instalación:\n" + ex.Message, "SignalCopilot", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    _installBtn.Enabled = true;
                    _browseBtn.Enabled = true;
                    _pathBox.Enabled = true;
                }));
            }
            finally
            {
                try { if (isTemp && tempZip != null && File.Exists(tempZip)) File.Delete(tempZip); } catch { }
                try { if (Directory.Exists(extractDir)) Directory.Delete(extractDir, true); } catch { }
            }
        }

        [STAThread]
        public static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm());
        }
    }
}
