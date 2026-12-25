using System.Diagnostics;
using System.Security.Cryptography;
using Ace.Adapters.System;

namespace Ace.Adapters.Tests;

public sealed class DoomSidecarAdapterTests
{
    [Fact]
    public void VerificarInstalacao_DetectaAusenciaParcialEProntoEmBinDoom()
    {
        var raiz = CriarPastaTemporaria();
        try
        {
            using var adapter = new DoomSidecarAdapter(raiz, (_, _, _, _) => Task.CompletedTask);
            var inicial = adapter.VerificarInstalacao();
            Assert.False(inicial.EngineInstalada);
            Assert.False(inicial.WadInstalado);
            Assert.False(inicial.ProntoParaJogar);

            Directory.CreateDirectory(inicial.PastaCache);
            File.WriteAllText(inicial.CaminhoEngine, "stub-exe");
            var parcial = adapter.VerificarInstalacao();
            Assert.True(parcial.EngineInstalada);
            Assert.False(parcial.WadInstalado);
            Assert.False(parcial.ProntoParaJogar);

            File.WriteAllText(parcial.CaminhoWad, "IWAD-freedoom1");
            var pronto = adapter.VerificarInstalacao();
            Assert.True(pronto.EngineInstalada);
            Assert.True(pronto.WadInstalado);
            Assert.True(pronto.ProntoParaJogar);
        }
        finally
        {
            Directory.Delete(raiz, recursive: true);
        }
    }

    [Fact]
    public void CriarStartInfo_ForcaExclusivamenteFreedoom1WadEConfigsIsolados()
    {
        var pasta = Path.Combine("C:", "ACE", "bin", "doom");
        var exe = Path.Combine(pasta, DoomSidecarAdapter.ExeChocolateDoom);
        var wad = Path.Combine(pasta, DoomSidecarAdapter.NomeWadFreedoom);
        var saves = Path.Combine(pasta, "saves");

        var psi = DoomSidecarAdapter.CriarStartInfo(exe, wad, pasta, saves);

        Assert.Equal(exe, psi.FileName);
        Assert.Equal(pasta, psi.WorkingDirectory);
        Assert.False(psi.UseShellExecute);
        Assert.Equal(["-iwad", wad, "-savedir", saves, "-config", Path.Combine(pasta, "default.cfg"), "-extraconfig", Path.Combine(pasta, "chocolate-doom.cfg")], psi.ArgumentList);
        Assert.DoesNotContain(psi.ArgumentList, arg => arg.Contains("DOOM.WAD", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public async Task ProvisionarAsync_QuandoJaInstaladoNaoDisparaDownloads()
    {
        var raiz = CriarPastaTemporaria();
        try
        {
            var downloadsChamados = 0;
            using var adapter = new DoomSidecarAdapter(raiz, (_, _, _, _) =>
            {
                downloadsChamados++;
                return Task.CompletedTask;
            });

            var status = adapter.VerificarInstalacao();
            Directory.CreateDirectory(status.PastaCache);
            File.WriteAllText(status.CaminhoEngine, "exe");
            File.WriteAllText(status.CaminhoWad, "wad");

            var resultado = await adapter.ProvisionarAsync();
            Assert.True(resultado.ProntoParaJogar);
            Assert.Equal(0, downloadsChamados);
        }
        finally
        {
            Directory.Delete(raiz, recursive: true);
        }
    }

    [Fact]
    public async Task ProvisionarAsync_RejeitaArquivoComSha256InvalidoSemCorromperCache()
    {
        var raiz = CriarPastaTemporaria();
        try
        {
            using var adapter = new DoomSidecarAdapter(raiz, async (_, destino, _, ct) =>
            {
                await File.WriteAllTextAsync(destino, "conteudo-adulterado", ct);
            });

            var ex = await Assert.ThrowsAsync<InvalidOperationException>(() => adapter.ProvisionarAsync());
            Assert.Contains("SHA-256", ex.Message, StringComparison.Ordinal);
            Assert.False(adapter.VerificarInstalacao().EngineInstalada);
            Assert.False(adapter.VerificarInstalacao().WadInstalado);
        }
        finally
        {
            Directory.Delete(raiz, recursive: true);
        }
    }

    [Fact]
    public void ValidarSha256Obrigatorio_AceitaHashCorretoERejeitaAdulterado()
    {
        var raiz = CriarPastaTemporaria();
        try
        {
            var arquivo = Path.Combine(raiz, "teste.bin");
            var payload = "freedoom-payload"u8.ToArray();
            File.WriteAllBytes(arquivo, payload);
            var hashValido = Convert.ToHexStringLower(SHA256.HashData(payload));

            DoomSidecarAdapter.ValidarSha256Obrigatorio(arquivo, hashValido, "teste.bin");

            Assert.Throws<InvalidOperationException>(() =>
                DoomSidecarAdapter.ValidarSha256Obrigatorio(arquivo, new string('0', 64), "teste.bin"));
        }
        finally
        {
            Directory.Delete(raiz, recursive: true);
        }
    }

    [Fact]
    public async Task ExecutarPartidaAsync_QuandoInstaladoIniciaSubprocessoComFreedoom1Wad()
    {
        var raiz = CriarPastaTemporaria();
        try
        {
            ProcessStartInfo? capturado = null;
            using var adapter = new DoomSidecarAdapter(
                raiz,
                (_, _, _, _) => Task.CompletedTask,
                psi =>
                {
                    capturado = psi;
                    return Process.Start(new ProcessStartInfo
                    {
                        FileName = OperatingSystem.IsWindows() ? "cmd.exe" : "/bin/sh",
                        Arguments = OperatingSystem.IsWindows() ? "/c exit 0" : "-c \"exit 0\"",
                        CreateNoWindow = true,
                        UseShellExecute = false,
                    });
                });

            var status = adapter.VerificarInstalacao();
            Directory.CreateDirectory(status.PastaCache);
            File.WriteAllText(status.CaminhoEngine, "exe");
            File.WriteAllText(status.CaminhoWad, "wad");

            var codigo = await adapter.ExecutarPartidaAsync();

            Assert.Equal(0, codigo);
            Assert.NotNull(capturado);
            Assert.Contains(status.CaminhoWad, capturado!.ArgumentList);
            Assert.True(Directory.Exists(Path.Combine(status.PastaCache, "saves")));
        }
        finally
        {
            Directory.Delete(raiz, recursive: true);
        }
    }

    private static string CriarPastaTemporaria()
    {
        var dir = Path.Combine(Path.GetTempPath(), "ace_doom_test_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        return dir;
    }
}
