using Ace.Adapters.System;

namespace Ace.Adapters.Tests;

public sealed class QBittorrentManagedTests : IDisposable
{
    private readonly string _tempDir;

    public QBittorrentManagedTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_qb_mgr_test_{Guid.NewGuid():N}");
        Directory.CreateDirectory(_tempDir);
    }

    public void Dispose()
    {
        if (Directory.Exists(_tempDir))
        {
            Directory.Delete(_tempDir, recursive: true);
        }
    }

    [Fact]
    public void Pbkdf2_GeraEValidaFormatoQtByteArray()
    {
        var senha = QBittorrentPbkdf2.GerarSenhaWebUi();
        var hash = QBittorrentPbkdf2.GerarHashPbkdf2(senha);

        Assert.StartsWith("@ByteArray(", hash);
        Assert.EndsWith(")", hash);
        Assert.True(QBittorrentPbkdf2.ValidarHashPbkdf2(senha, hash));
        Assert.True(QBittorrentPbkdf2.ValidarHashPbkdf2(senha, $"\"{hash}\""));
        Assert.False(QBittorrentPbkdf2.ValidarHashPbkdf2("senha-errada", hash));
    }

    [Fact]
    public void IniManager_AtualizaIdempotentementePreservandoSecoesEChavesDesconhecidas()
    {
        var profileDir = Path.Combine(_tempDir, "qb_profile");
        var iniPath = QBittorrentIniManager.ObterCaminhoIniPerfil(profileDir);
        Directory.CreateDirectory(Path.GetDirectoryName(iniPath)!);

        File.WriteAllText(iniPath, "[Preferences]\nCustomKey=preserve-me\nWebUI\\Port=8080\n");
        var hash = QBittorrentPbkdf2.GerarHashPbkdf2("segredo123");

        QBittorrentIniManager.GarantirConfiguracaoIni(profileDir, 18082, "ace", hash, portaBt: 51234);
        var linhas = QBittorrentIniManager.LerLinhasIniQt(iniPath);

        Assert.Equal("true", QBittorrentIniManager.LerValorChaveIni(linhas, "LegalNotice", "Accepted"));
        Assert.Equal("18082", QBittorrentIniManager.LerValorChaveIni(linhas, "Preferences", @"WebUI\Port"));
        Assert.Equal("preserve-me", QBittorrentIniManager.LerValorChaveIni(linhas, "Preferences", "CustomKey"));
        Assert.Equal($"\"{hash}\"", QBittorrentIniManager.LerValorChaveIni(linhas, "Preferences", @"WebUI\Password_PBKDF2"));
        Assert.Equal("51234", QBittorrentIniManager.LerValorChaveIni(linhas, "BitTorrent", @"Session\Port"));
    }

    [Fact]
    public void ProcessManager_SelecionaPortaLivrePreparaCredenciaisELancaPerfilIsolado()
    {
        var binQb = Path.Combine(_tempDir, "bin", "qbittorrent", "qbittorrent.exe");
        Directory.CreateDirectory(Path.GetDirectoryName(binQb)!);
        File.WriteAllBytes(binQb, []);

        var detector = new DetectorFerramentas(_tempDir, envGetter: _ => null);
        IReadOnlyList<string>? cmdCapturado = null;
        var tentativasOnline = 0;

        var mgr = new QBittorrentProcessManager(
            detector,
            processStarter: cmd =>
            {
                cmdCapturado = cmd;
                return null;
            },
            verificadorPorta: porta => porta != 18080,
            sleeper: _ => { });

        var profileDir = Path.Combine(_tempDir, "perfil");
        var prep = mgr.GarantirPerfilECredenciais(profileDir, "http://127.0.0.1:18080", "ace", "");
        Assert.Equal(18081, prep.Porta);
        Assert.Equal("http://127.0.0.1:18081", prep.Url);
        Assert.True(prep.AlterouCredenciais);
        Assert.True(File.Exists(prep.IniPath));

        var (sucesso, _) = mgr.GarantirEmExecucao(
            string.Empty,
            profileDir,
            prep.Url,
            () => Interlocked.Increment(ref tentativasOnline) >= 2);

        Assert.True(sucesso);
        Assert.NotNull(cmdCapturado);
        Assert.Contains(cmdCapturado!, arg => arg.StartsWith("--profile=", StringComparison.Ordinal));

        var iniTexto = File.ReadAllText(prep.IniPath);
        Assert.Contains("CheckForUpdates=false", iniTexto, StringComparison.Ordinal);
        Assert.Contains(@"General\StartMinimized=true", iniTexto, StringComparison.Ordinal);
        Assert.Contains(@"General\NoSplashScreen=true", iniTexto, StringComparison.Ordinal);
        Assert.Contains(@"General\CloseToTray=true", iniTexto, StringComparison.Ordinal);
    }
}
