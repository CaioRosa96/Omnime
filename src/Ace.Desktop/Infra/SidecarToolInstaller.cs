using Ace.Adapters.Integrations;
using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Desktop.Infra;

/// <summary>Provisionamento portátil em bin/ e via Winget para ferramentas externas sidecar.</summary>
public sealed class SidecarToolInstaller : IToolInstallerPort
{
    private readonly DetectorFerramentas _detector;
    private readonly GithubReleaseAdapter _github;
    private readonly WingetCliAdapter _winget;

    public SidecarToolInstaller(
        DetectorFerramentas detector,
        GithubReleaseAdapter github,
        WingetCliAdapter winget)
    {
        _detector = detector ?? throw new ArgumentNullException(nameof(detector));
        _github = github ?? throw new ArgumentNullException(nameof(github));
        _winget = winget ?? throw new ArgumentNullException(nameof(winget));
    }

    public string WingetIdMpchc => WingetCliAdapter.WingetIdMpchc;
    public string WingetIdQBittorrent => WingetCliAdapter.WingetIdQBittorrent;
    public string WingetIdMkvToolNix => WingetCliAdapter.WingetIdMkvToolNix;

    public async Task<bool> InstalarViaWingetAsync(string pacoteId, CancellationToken ct = default)
    {
        var ok = await _winget.InstalarViaWingetAsync(pacoteId, ct).ConfigureAwait(false);
        if (ok && string.Equals(pacoteId, WingetIdMpchc, StringComparison.OrdinalIgnoreCase))
        {
            ConfigurarWebServerMpchcSistema();
        }
        return ok;
    }

    public bool ConfigurarWebServerMpchcSistema()
        => MpchcRegistryConfigurator.GarantirWebServerRegistroHkcu();

    public async Task<string> BaixarTradutorAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        var pastaDestino = _detector.PastaPortatil(DetectorFerramentas.PastaTradutor);
        Directory.CreateDirectory(pastaDestino);

        var release = await _github.ObterUltimaReleaseAsync(InfoVersao.UrlApiTradutorReleases, ct).ConfigureAwait(false)
            ?? throw new InvalidOperationException("Nenhuma release encontrada para TradutorDeLegendas.");
        var asset = SemVerHelper.SelecionarAssetTradutor(release.Assets)
            ?? throw new InvalidOperationException("Nenhum asset compatível encontrado na release do Tradutor.");
        var shaEsperado = await _github.ResolverSha256AssetAsync(release, asset, ct).ConfigureAwait(false);

        if (asset.Name.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
        {
            await BaixarEExtrairZipAsync(asset, shaEsperado, pastaDestino, preservarIni: false, aoProgredir, ct).ConfigureAwait(false);
        }
        else
        {
            var nomeDestino = asset.Name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)
                ? "TradutorLegendas.exe"
                : asset.Name;
            var destExe = Path.Combine(pastaDestino, nomeDestino);
            var stagingExe = $"{destExe}.staging";
            await _github.BaixarArquivoSeguroAsync(asset.DownloadUrl, stagingExe, aoProgredir, ct).ConfigureAwait(false);
            ValidarShaSePresente(stagingExe, shaEsperado, asset.Name);
            File.Move(stagingExe, destExe, overwrite: true);
        }

        var det = _detector.DetectarTradutor();
        if (det.Encontrado && File.Exists(det.Caminho))
        {
            var shaReal = shaEsperado ?? GithubReleaseAdapter.CalcularSha256Arquivo(det.Caminho);
            SemVerHelper.GravarManifestoTradutor(pastaDestino, release.TagName, asset.Name, shaReal);
        }
        return det.Caminho;
    }

    public async Task<string> BaixarMpchcPortatilAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        var pastaDestino = _detector.PastaPortatil(DetectorFerramentas.PastaMpchc);
        Directory.CreateDirectory(pastaDestino);

        var release = await _github.ObterUltimaReleaseAsync(InfoVersao.UrlApiMpchcReleases, ct).ConfigureAwait(false)
            ?? throw new InvalidOperationException("Nenhuma release encontrada para MPC-HC.");
        var asset = SemVerHelper.SelecionarAssetMpchc(release.Assets)
            ?? throw new InvalidOperationException("Nenhum pacote portátil x64 encontrado para MPC-HC.");

        await BaixarEExtrairZipAsync(asset, shaEsperado: null, pastaDestino, preservarIni: true, aoProgredir, ct).ConfigureAwait(false);
        MpchcRegistryConfigurator.GarantirConfigIniPortatil(pastaDestino);
        return _detector.DetectarMpchc().Caminho;
    }

    private async Task BaixarEExtrairZipAsync(
        GithubReleaseAsset asset,
        string? shaEsperado,
        string pastaDestino,
        bool preservarIni,
        Action<double, string>? aoProgredir,
        CancellationToken ct)
    {
        var tmpDir = Directory.CreateTempSubdirectory("ace_tool_").FullName;
        try
        {
            var caminhoZip = Path.Combine(tmpDir, Path.GetFileName(asset.Name));
            await _github.BaixarArquivoSeguroAsync(asset.DownloadUrl, caminhoZip, aoProgredir, ct).ConfigureAwait(false);
            ValidarShaSePresente(caminhoZip, shaEsperado, asset.Name);

            var pastaExt = Path.Combine(tmpDir, "extraido");
            GithubReleaseAdapter.ExtrairZipSeguro(caminhoZip, pastaExt);
            var origem = AchatarSeSubpastaUnica(pastaExt);
            CopiarPreservandoInis(origem, pastaDestino, preservarIni);
        }
        finally
        {
            try { Directory.Delete(tmpDir, recursive: true); } catch { }
        }
    }

    private static void ValidarShaSePresente(string caminho, string? shaEsperado, string nomeAsset)
    {
        if (!string.IsNullOrWhiteSpace(shaEsperado) && !GithubReleaseAdapter.VerificarSha256(caminho, shaEsperado))
        {
            try { File.Delete(caminho); } catch { }
            throw new InvalidOperationException($"Falha na verificação SHA-256 para '{nomeAsset}'.");
        }
    }

    private static string AchatarSeSubpastaUnica(string pasta)
    {
        var arquivos = Directory.GetFiles(pasta);
        var dirs = Directory.GetDirectories(pasta);
        return arquivos.Length == 0 && dirs.Length == 1 ? dirs[0] : pasta;
    }

    private static void CopiarPreservandoInis(string origem, string destino, bool preservarIni)
    {
        foreach (var dir in Directory.GetDirectories(origem, "*", SearchOption.AllDirectories))
        {
            var rel = Path.GetRelativePath(origem, dir);
            Directory.CreateDirectory(Path.Combine(destino, rel));
        }

        foreach (var arq in Directory.GetFiles(origem, "*", SearchOption.AllDirectories))
        {
            var rel = Path.GetRelativePath(origem, arq);
            var alvo = Path.Combine(destino, rel);
            if (preservarIni && alvo.EndsWith(".ini", StringComparison.OrdinalIgnoreCase) && File.Exists(alvo))
            {
                continue;
            }
            var pai = Path.GetDirectoryName(alvo);
            if (!string.IsNullOrEmpty(pai))
            {
                Directory.CreateDirectory(pai);
            }
            File.Copy(arq, alvo, overwrite: true);
        }
    }
}
