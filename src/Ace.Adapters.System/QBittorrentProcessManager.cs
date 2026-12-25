using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using Ace.Ports;

namespace Ace.Adapters.System;

/// <summary>Provisiona perfil isolado, garante instância única e encerra qBittorrent gerenciado.</summary>
public sealed class QBittorrentProcessManager : IManagedQBittorrentPort
{
    public const int PortaWebUiPadrao = 18080;
    public const int PortaWebUiMax = 18099;

    private readonly DetectorFerramentas _detector;
    private readonly Func<IReadOnlyList<string>, Process?> _processStarter;
    private readonly Func<int, bool> _verificadorPorta;
    private readonly Func<DateTimeOffset> _relogio;
    private readonly Action<TimeSpan> _sleeper;
    private readonly TimeSpan _timeoutInicio;
    private readonly TimeSpan _cooldownFalha;
    private readonly Lock _lock = new();
    private Process? _processo;
    private bool _iniciadoPeloAce;
    private DateTimeOffset? _ultimaFalhaTs;

    public QBittorrentProcessManager(
        DetectorFerramentas detector,
        Func<IReadOnlyList<string>, Process?>? processStarter = null,
        Func<int, bool>? verificadorPorta = null,
        Func<DateTimeOffset>? relogio = null,
        Action<TimeSpan>? sleeper = null,
        TimeSpan? timeoutInicio = null,
        TimeSpan? cooldownFalha = null)
    {
        _detector = detector ?? throw new ArgumentNullException(nameof(detector));
        _processStarter = processStarter ?? LancarProcessoMinimizado;
        _verificadorPorta = verificadorPorta ?? PortaLoopbackLivre;
        _relogio = relogio ?? (() => DateTimeOffset.UtcNow);
        _sleeper = sleeper ?? Thread.Sleep;
        _timeoutInicio = timeoutInicio is { TotalSeconds: >= 1 } ? timeoutInicio.Value : TimeSpan.FromSeconds(10);
        _cooldownFalha = cooldownFalha ?? TimeSpan.FromSeconds(45);
    }

    public string DetectarExecutavel(string caminhoCustomizado = "")
    {
        var cand = (caminhoCustomizado ?? string.Empty).Trim();
        if (!string.IsNullOrEmpty(cand) && File.Exists(cand))
        {
            return Path.GetFullPath(cand);
        }
        var det = _detector.DetectarQBittorrent();
        return det.Encontrado ? det.Caminho : string.Empty;
    }

    public int ResolverPortaWebUiDisponivel(int portaPreferida = PortaWebUiPadrao)
    {
        var candidatos = new List<int> { portaPreferida };
        for (var p = PortaWebUiPadrao; p <= PortaWebUiMax; p++)
        {
            if (p != portaPreferida)
            {
                candidatos.Add(p);
            }
        }
        foreach (var porta in candidatos)
        {
            if (porta is >= 1024 and <= 65535 && _verificadorPorta(porta))
            {
                return porta;
            }
        }
        return portaPreferida;
    }

    public ResultadoPreparacaoQB GarantirPerfilECredenciais(
        string profileDir,
        string urlAtual,
        string usuarioAtual,
        string senhaAtual)
    {
        var caminhoIni = QBittorrentIniManager.ObterCaminhoIniPerfil(profileDir);
        var linhasIni = QBittorrentIniManager.LerLinhasIniQt(caminhoIni);

        var usuario = string.IsNullOrWhiteSpace(usuarioAtual) ? "ace" : usuarioAtual.Trim();
        var senha = senhaAtual ?? string.Empty;
        var alterou = false;
        if (string.IsNullOrEmpty(senha) || senha == "adminadmin")
        {
            senha = QBittorrentPbkdf2.GerarSenhaWebUi();
            alterou = true;
        }

        var portaIniRaw = QBittorrentIniManager.LerValorChaveIni(linhasIni, "Preferences", @"WebUI\Port");
        var portaBase = ExtrairPortaUrl(urlAtual, PortaWebUiPadrao);
        if (int.TryParse(portaIniRaw, NumberStyles.Integer, CultureInfo.InvariantCulture, out var portaIni))
        {
            portaBase = portaIni;
        }
        if (urlAtual.Trim() == "http://127.0.0.1:8080" && !File.Exists(caminhoIni))
        {
            portaBase = PortaWebUiPadrao;
        }

        var porta = ResolverPortaWebUiDisponivel(portaBase);
        var novaUrl = $"http://127.0.0.1:{porta}";
        if (novaUrl != (urlAtual ?? string.Empty).Trim() || usuario != (usuarioAtual ?? string.Empty).Trim())
        {
            alterou = true;
        }

        var hashAtual = QBittorrentIniManager.LerValorChaveIni(linhasIni, "Preferences", @"WebUI\Password_PBKDF2") ?? string.Empty;
        var hashFinal = QBittorrentPbkdf2.ValidarHashPbkdf2(senha, hashAtual)
            ? hashAtual.Trim().Trim('"', '\'')
            : QBittorrentPbkdf2.GerarHashPbkdf2(senha);

        var iniGravado = QBittorrentIniManager.GarantirConfiguracaoIni(profileDir, porta, usuario, hashFinal);
        return new ResultadoPreparacaoQB(novaUrl, usuario, senha, porta, iniGravado, alterou);
    }

    public (bool Sucesso, string Mensagem) GarantirEmExecucao(
        string exePath,
        string profileDir,
        string url,
        Func<bool> testarOnline,
        bool forcar = false)
    {
        lock (_lock)
        {
            if (testarOnline())
            {
                return (true, "qBittorrent conectado.");
            }

            var agora = _relogio();
            if (!forcar && _ultimaFalhaTs.HasValue && (agora - _ultimaFalhaTs.Value) < _cooldownFalha)
            {
                return (false, "Aguardando intervalo antes de tentar iniciar o qBittorrent novamente.");
            }

            var exe = DetectarExecutavel(exePath);
            if (string.IsNullOrEmpty(exe))
            {
                _ultimaFalhaTs = _relogio();
                return (false, "Executável do qBittorrent não encontrado.");
            }

            var perfilAbs = Path.GetFullPath(profileDir);
            Directory.CreateDirectory(perfilAbs);

            Process? proc;
            try
            {
                proc = _processStarter([exe, $"--profile={perfilAbs}", "--no-splash"]);
            }
            catch (Exception exc)
            {
                _ultimaFalhaTs = _relogio();
                return (false, $"Falha ao iniciar qBittorrent: {exc.Message}");
            }

            _processo = proc;
            _iniciadoPeloAce = true;

            var inicio = _relogio();
            var esperaMs = 250;
            while ((_relogio() - inicio) < _timeoutInicio)
            {
                if (testarOnline())
                {
                    _ultimaFalhaTs = null;
                    return (true, "qBittorrent iniciado e conectado.");
                }
                if (proc is not null && proc.HasExited)
                {
                    _ultimaFalhaTs = _relogio();
                    return (false, "qBittorrent encerrou antes de responder na WebUI.");
                }
                _sleeper(TimeSpan.FromMilliseconds(esperaMs));
                esperaMs = Math.Min(500, esperaMs + 50);
            }

            if (testarOnline())
            {
                _ultimaFalhaTs = null;
                return (true, "qBittorrent iniciado e conectado.");
            }

            _ultimaFalhaTs = _relogio();
            return (false, "qBittorrent iniciado, mas a WebUI não respondeu dentro do tempo limite.");
        }
    }

    public bool EncerrarSeGerenciado(Func<bool> encerrarApiCallback)
    {
        lock (_lock)
        {
            if (!_iniciadoPeloAce)
            {
                return false;
            }
            var proc = _processo;
            var ok = false;
            try
            {
                ok = encerrarApiCallback();
            }
            catch
            {
                ok = false;
            }

            if (ok && proc is not null)
            {
                try
                {
                    proc.WaitForExit(4000);
                }
                catch
                {
                    // Ignora falha ao aguardar saída do processo externo.
                }
            }
            _iniciadoPeloAce = false;
            _processo = null;
            return ok;
        }
    }

    private static bool PortaLoopbackLivre(int porta)
    {
        try
        {
            using var listener = new TcpListener(IPAddress.Loopback, porta);
            listener.Start();
            listener.Stop();
            return true;
        }
        catch
        {
            return false;
        }
    }

    private static int ExtrairPortaUrl(string? url, int padrao)
    {
        if (Uri.TryCreate((url ?? string.Empty).Trim(), UriKind.Absolute, out var uri) && uri.Port is >= 1 and <= 65535)
        {
            return uri.Port;
        }
        return padrao;
    }

    private static Process? LancarProcessoMinimizado(IReadOnlyList<string> cmd)
    {
        var psi = new ProcessStartInfo
        {
            FileName = cmd[0],
            UseShellExecute = OperatingSystem.IsWindows(),
            CreateNoWindow = true,
            WindowStyle = ProcessWindowStyle.Minimized,
        };
        for (var i = 1; i < cmd.Count; i++)
        {
            psi.ArgumentList.Add(cmd[i]);
        }
        return Process.Start(psi);
    }
}
