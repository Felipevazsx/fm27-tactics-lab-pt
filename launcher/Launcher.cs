// FM27 Tactics Lab PT 3.0 (base v1211, FM27 27.2) - iniciador.
// Sobe o backend Python (modo HTTP local) e abre a interface numa janela própria com WebView2
// (fallback: janela de app do Edge).
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Windows.Forms;
using System.Drawing;
using System.Runtime.InteropServices;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: System.Reflection.AssemblyTitle("FM27 Tactics Lab PT")]
[assembly: System.Reflection.AssemblyProduct("FM27 Tactics Lab PT")]
[assembly: System.Reflection.AssemblyVersion("3.0.0.0")]

static class Launcher
{
    const string Title = "FM27 Tactics Lab PT";

    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        try { SetProcessDPIAware(); } catch { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool created;
        using (var mutex = new Mutex(true, "Local\\FM27TacticsLabPT3_Launcher", out created))
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string app = Path.Combine(baseDir, "app");
            string python = Path.Combine(app, "python", "python.exe");
            if (!File.Exists(python))
            {
                Fail("Não encontrei a pasta 'app' ao lado do executável.\n\nMantenha o FM27-Tactics-Lab-PT.exe dentro da pasta FM27-Tactics-Lab-PT (junto da pasta app).");
                return 1;
            }
            string data = DataFolder(args);
            Directory.CreateDirectory(data);
            Directory.CreateDirectory(Path.Combine(data, "logs"));
            string portFile = Path.Combine(data, "pt-launcher.port");

            if (OriginalLabRunning())
            {
                var r = MessageBox.Show("O FM27 Tactics Lab original está aberto.\n\nOs dois disputam a CPU e o motor do jogo. Feche o original antes de continuar.\n\nAbrir mesmo assim?",
                    Title, MessageBoxButtons.YesNo, MessageBoxIcon.Warning);
                if (r != DialogResult.Yes) return 0;
            }

            // Reaproveita um backend que ficou rodando um experimento em segundo plano.
            int port = 0;
            Process backend = null;
            if (File.Exists(portFile))
            {
                int saved;
                if (int.TryParse(File.ReadAllText(portFile).Trim(), out saved) && Alive(saved)) port = saved;
            }
            if (!created && port == 0)
            {
                MessageBox.Show("O Lab PT já está abrindo. Aguarde alguns segundos.", Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return 0;
            }
            if (port == 0)
            {
                port = FreePort(8765);
                backend = StartBackend(app, python, data, port);
                File.WriteAllText(portFile, port.ToString());
                var started = DateTime.Now;
                while (!Alive(port))
                {
                    if (backend.HasExited)
                    {
                        Fail("O backend do Lab fechou ao iniciar.\n\nVeja o log em:\n" + Path.Combine(data, "logs", "pt-backend.log"));
                        return 2;
                    }
                    if ((DateTime.Now - started).TotalSeconds > 120)
                    {
                        Fail("O backend do Lab não respondeu em 2 minutos.\n\nVeja o log em:\n" + Path.Combine(data, "logs", "pt-backend.log"));
                        Kill(backend);
                        return 3;
                    }
                    Thread.Sleep(300);
                }
            }

            string url = "http://127.0.0.1:" + port + "/";
            bool shown = RunWebView2(url, data);
            Process window = shown ? null : OpenWindow(url, data);
            if (shown) { }
            else if (window != null) window.WaitForExit();
            else
            {
                MessageBox.Show("O Lab abriu no seu navegador padrão:\n" + url + "\n\nClique em OK quando quiser encerrar o Lab.", Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
            }

            // Janela fechada: se houver experimento rodando, pergunta se continua em segundo plano.
            if (JobRunning(port))
            {
                var r = MessageBox.Show("Há um experimento rodando.\n\nSim = continuar em segundo plano (abra o Lab de novo para acompanhar).\nNão = parar agora (os jogos concluídos ficam salvos).",
                    Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (r == DialogResult.Yes) return 0;
            }
            StopBackend(port, backend);
            try { File.Delete(portFile); } catch { }
            return 0;
        }
    }

    static string DataFolder(string[] args)
    {
        for (int i = 0; i + 1 < args.Length; i++)
            if (args[i] == "--data") return Path.GetFullPath(args[i + 1]);
        // PT 3.0: pasta própria (formato de dados do v1211 é diferente; o Lab PT 2.x continua intacto na FM27TacticsDesktop).
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "FM27TacticsDesktop-PT3");
    }

    static Process StartBackend(string app, string python, string data, int port)
    {
        var psi = new ProcessStartInfo(python, "\"" + Path.Combine(app, "source", "desktop_server.py") + "\" --port " + port)
        {
            WorkingDirectory = Path.Combine(app, "engine"),
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardError = true,
            RedirectStandardOutput = true,
        };
        psi.EnvironmentVariables["FM27_ENGINE_ROOT"] = Path.Combine(app, "engine");
        psi.EnvironmentVariables["FM27_DESKTOP_DATA"] = data;
        psi.EnvironmentVariables["FM27_UI_LANGUAGE"] = "pt-BR";
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        var log = new StreamWriter(Path.Combine(data, "logs", "pt-backend.log"), false) { AutoFlush = true };
        log.WriteLine("FM27 Tactics Lab PT 3.0 - " + DateTime.Now);
        var p = new Process { StartInfo = psi };
        p.OutputDataReceived += (s, e) => { if (e.Data != null) lock (log) log.WriteLine(e.Data); };
        p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (log) log.WriteLine(e.Data); };
        p.Start();
        p.BeginOutputReadLine();
        p.BeginErrorReadLine();
        try { p.PriorityClass = ProcessPriorityClass.Normal; } catch { }
        return p;
    }

    // Janela nativa com WebView2: um processo próprio (FM27-Tactics-Lab-PT.exe), não um navegador.
    static bool RunWebView2(string url, string data)
    {
        string version = null;
        try { version = CoreWebView2Environment.GetAvailableBrowserVersionString(); } catch { }
        if (string.IsNullOrEmpty(version)) return false;

        var form = new Form
        {
            Text = Title + " 3.0",
            StartPosition = FormStartPosition.CenterScreen,
            Size = new Size(1500, 950),
            MinimumSize = new Size(900, 600),
            BackColor = Color.FromArgb(14, 17, 22),
        };
        try { form.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        var web = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.FromArgb(14, 17, 22) };
        form.Controls.Add(web);
        bool failed = false;

        form.Load += async (s, e) =>
        {
            try
            {
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(data, "pt-webview2"));
                await web.EnsureCoreWebView2Async(env);
                var core = web.CoreWebView2;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.AreDevToolsEnabled = true;
                core.DocumentTitleChanged += (s2, e2) => { try { form.Text = core.DocumentTitle; } catch { } };
                // Links para fora do Lab (ex.: sites) abrem no navegador padrão; páginas do Lab abrem em nova janela WebView2.
                core.NewWindowRequested += (s2, e2) =>
                {
                    if (!e2.Uri.StartsWith(url, StringComparison.OrdinalIgnoreCase))
                    {
                        e2.Handled = true;
                        try { Process.Start(e2.Uri); } catch { }
                    }
                };
                web.Source = new Uri(url);
            }
            catch (Exception ex)
            {
                failed = true;
                MessageBox.Show("Não consegui iniciar o WebView2:\n" + ex.Message + "\n\nVou abrir o Lab no Edge.", Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                form.Close();
            }
        };
        Application.Run(form);
        return !failed;
    }

    static Process OpenWindow(string url, string data)
    {
        string edge = FindEdge();
        if (edge != null)
        {
            string profile = Path.Combine(data, "pt-window");
            var psi = new ProcessStartInfo(edge,
                "--app=" + url + " --user-data-dir=\"" + profile + "\" --no-first-run --no-default-browser-check --window-size=1500,950 --disable-features=Translate")
            { UseShellExecute = false };
            try { return Process.Start(psi); } catch { }
        }
        try { Process.Start(url); } catch { }
        return null;
    }

    static string FindEdge()
    {
        foreach (var hive in new[] { Registry.CurrentUser, Registry.LocalMachine })
        {
            try
            {
                using (var k = hive.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"))
                {
                    var v = k == null ? null : k.GetValue("") as string;
                    if (!string.IsNullOrEmpty(v) && File.Exists(v)) return v;
                }
            }
            catch { }
        }
        foreach (var root in new[] { Environment.GetEnvironmentVariable("ProgramFiles(x86)"), Environment.GetEnvironmentVariable("ProgramFiles") })
        {
            if (root == null) continue;
            var p = Path.Combine(root, @"Microsoft\Edge\Application\msedge.exe");
            if (File.Exists(p)) return p;
        }
        return null;
    }

    static bool OriginalLabRunning()
    {
        try
        {
            return Process.GetProcesses().Any(p =>
            {
                try { return p.ProcessName.StartsWith("FM27-Tactics-Lab-v", StringComparison.OrdinalIgnoreCase) || p.ProcessName.Equals("FM27TacticsDesktop", StringComparison.OrdinalIgnoreCase); }
                catch { return false; }
            });
        }
        catch { return false; }
    }

    static int FreePort(int preferred)
    {
        for (int port = preferred; port < preferred + 200; port++)
        {
            try
            {
                var l = new TcpListener(IPAddress.Loopback, port);
                l.Start(); l.Stop();
                return port;
            }
            catch (SocketException) { }
        }
        var any = new TcpListener(IPAddress.Loopback, 0);
        any.Start(); int p2 = ((IPEndPoint)any.LocalEndpoint).Port; any.Stop();
        return p2;
    }

    static string Get(int port, string path, int timeoutMs)
    {
        var req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + path);
        req.Timeout = timeoutMs; req.ReadWriteTimeout = timeoutMs; req.Proxy = null;
        using (var resp = req.GetResponse())
        using (var r = new StreamReader(resp.GetResponseStream()))
            return r.ReadToEnd();
    }

    static bool Alive(int port)
    {
        try { return Get(port, "/api/locale", 1500).Contains("language"); } catch { return false; }
    }

    static bool JobRunning(int port)
    {
        try
        {
            string s = Get(port, "/api/jobs?brief=1", 10000);
            return s.Contains("\"status\": \"running\"") || s.Contains("\"status\": \"queued\"")
                || s.Contains("\"status\":\"running\"") || s.Contains("\"status\":\"queued\"");
        }
        catch { return false; }
    }

    static void StopBackend(int port, Process backend)
    {
        if (backend != null) { Kill(backend); return; }
        // Backend de uma sessão anterior: encerra pelo dono da porta.
        try
        {
            foreach (var p in Process.GetProcessesByName("python"))
            {
                try
                {
                    if (p.MainModule.FileName.IndexOf("FM27-Tactics-Lab-PT", StringComparison.OrdinalIgnoreCase) >= 0) Kill(p);
                }
                catch { }
            }
        }
        catch { }
    }

    static void Kill(Process p)
    {
        try { if (!p.HasExited) p.Kill(); } catch { }
    }

    static void Fail(string message)
    {
        MessageBox.Show(message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
