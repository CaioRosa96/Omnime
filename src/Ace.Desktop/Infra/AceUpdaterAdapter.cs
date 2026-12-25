using System.Net;
using Ace.Adapters.Integrations;
using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Desktop.Infra;

/// <summary>Verificador SemVer e auto-atualizador seguro SHA-256 para ACE (--onedir) e TradutorDeLegendas.</summary>
public sealed class AceUpdaterAdapter : IUpdaterPort
{
    private readonly DetectorFerramentas _detector;
    private readonly GithubReleaseAdapter _github;
    private readonly IToolInstallerPort _installer;
    private readonly string? _diretorioAppOverride;
    private readonly bool? _compiladoOverride;

    public AceUpdaterAdapter(
        DetectorFerramentas detector,
        GithubReleaseAdapter github,
        IToolInstallerPort installer,
        string? diretorioAppOverride = null,
        bool? executandoCompiladoOverride = null)
    {
        _detector = detector ?? throw new ArgumentNullException(nameof(detector));
        _github = github ?? throw new ArgumentNullException(nameof(github));
        _installer = installer ?? throw new ArgumentNullException(nameof(installer));
        _diretorioAppOverride = diretorioAppOverride;
        _compiladoOverride = executandoCompiladoOverride;
    }

    public bool ExecutandoCompilado()
    {
        if (_compiladoOverride.HasValue)
        {
            return _compiladoOverride.Value;
        }
        var proc = Environment.ProcessPath ?? string.Empty;
        return proc.EndsWith("ACE.exe", StringComparison.OrdinalIgnoreCase)
               && !proc.Contains(@"\bin\Debug\", StringComparison.OrdinalIgnoreCase)
               && !proc.Contains(@"\bin\Release\", StringComparison.OrdinalIgnoreCase);
    }

    public async Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoAceAsync(
        string versaoAtual,
        CancellationToken ct = default)
    {
        var compilado = ExecutandoCompilado();
        var modo = compilado ? "compiled" : "source";
        var dirApp = ResolverDiretorioApp();
        var atualLimpa = SemVerHelper.FormatarSemVerLimpo(versaoAtual);

        try
        {
            var rel = await _github.ObterUltimaReleaseAsync(InfoVersao.UrlApiReleases, ct).ConfigureAwait(false);
            if (rel is null || string.IsNullOrWhiteSpace(rel.TagName))
            {
                return new("ace", atualLimpa, Erro: "Nenhuma release pública disponível.", CodigoErro: "sem_release", ModoExecucao: modo);
            }

            var dispLimpa = SemVerHelper.FormatarSemVerLimpo(rel.TagName);
            var ehMaisNova = SemVerHelper.VersaoMaisRecente(rel.TagName, versaoAtual);
            var asset = ehMaisNova ? SemVerHelper.SelecionarAssetAce(rel.Assets) : null;
            var sha = asset is not null
                ? await _github.ResolverSha256AssetAsync(rel, asset, ct).ConfigureAwait(false) ?? string.Empty
                : string.Empty;

            var temPermissao = OnedirUpdateHelper.VerificarPermissaoEscrita(dirApp);
            var podeAuto = ehMaisNova
                && compilado
                && asset is not null
                && !string.IsNullOrEmpty(sha)
                && temPermissao;

            return new(
                Alvo: "ace",
                VersaoAtual: atualLimpa,
                VersaoDisponivel: dispLimpa,
                Disponivel: ehMaisNova,
                PodeAutoAtualizar: podeAuto,
                UrlRelease: rel.HtmlUrl,
                UrlDownload: asset?.DownloadUrl ?? string.Empty,
                NomeAsset: asset?.Name ?? string.Empty,
                Sha256Esperado: sha,
                NotasResumo: ResumirNotas(rel.Body),
                CodigoErro: compilado && !temPermissao ? "sem_permissao" : string.Empty,
                ModoExecucao: modo);
        }
        catch (Exception ex)
        {
            var (codigo, msg) = ResumirErroHttp(ex);
            return new("ace", atualLimpa, Erro: msg, CodigoErro: codigo, ModoExecucao: modo);
        }
    }

    public async Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync(
        CancellationToken ct = default)
    {
        var pastaTrad = _detector.PastaPortatil(DetectorFerramentas.PastaTradutor);
        var manifesto = SemVerHelper.LerManifestoTradutor(pastaTrad);
        var tagLocal = manifesto.GetValueOrDefault("tag", string.Empty);

        try
        {
            var rel = await _github.ObterUltimaReleaseAsync(InfoVersao.UrlApiTradutorReleases, ct).ConfigureAwait(false);
            if (rel is null || string.IsNullOrWhiteSpace(rel.TagName))
            {
                return new("tradutor", tagLocal, Erro: "Nenhuma release do Tradutor disponível.", CodigoErro: "sem_release");
            }

            var disp = SemVerHelper.FormatarSemVerLimpo(rel.TagName);
            var det = _detector.DetectarTradutor();
            var asset = SemVerHelper.SelecionarAssetTradutor(rel.Assets);
            var sha = asset is not null
                ? await _github.ResolverSha256AssetAsync(rel, asset, ct).ConfigureAwait(false) ?? string.Empty
                : string.Empty;

            bool disponivel = !det.Encontrado;
            if (det.Encontrado && det.Origem == DetectorFerramentas.OrigemPortatil)
            {
                if (!string.IsNullOrWhiteSpace(tagLocal)) { disponivel = SemVerHelper.VersaoMaisRecente(rel.TagName, tagLocal); }
                else if (!string.IsNullOrEmpty(sha) && File.Exists(det.Caminho))
                {
                    disponivel = !string.Equals(GithubReleaseAdapter.CalcularSha256Arquivo(det.Caminho), sha, StringComparison.OrdinalIgnoreCase);
                }
            }

            return new(
                Alvo: "tradutor",
                VersaoAtual: tagLocal,
                VersaoDisponivel: disp,
                Disponivel: disponivel,
                PodeAutoAtualizar: disponivel && asset is not null,
                UrlRelease: rel.HtmlUrl,
                UrlDownload: asset?.DownloadUrl ?? string.Empty,
                NomeAsset: asset?.Name ?? string.Empty,
                Sha256Esperado: sha,
                NotasResumo: ResumirNotas(rel.Body),
                ModoExecucao: det.Origem);
        }
        catch (Exception ex)
        {
            var (codigo, msg) = ResumirErroHttp(ex);
            return new("tradutor", tagLocal, Erro: msg, CodigoErro: codigo);
        }
    }

    public async Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(
        ResultadoVerificacaoAtualizacao resultado,
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
    {
        if (!resultado.Disponivel || string.IsNullOrWhiteSpace(resultado.UrlDownload))
        {
            throw new InvalidOperationException("Nenhuma atualização válida disponível para aplicar.");
        }
        GithubReleaseAdapter.ValidarUrlGithubHttps(resultado.UrlDownload);
        if (string.IsNullOrWhiteSpace(resultado.Sha256Esperado))
        {
            throw new InvalidOperationException("Atualização abortada por segurança: hash SHA-256 ausente na release.");
        }

        var dirApp = ResolverDiretorioApp();
        if (!OnedirUpdateHelper.VerificarPermissaoEscrita(dirApp))
        {
            throw new InvalidOperationException("Permissão de escrita insuficiente na pasta de instalação do ACE.");
        }

        var staging = Directory.CreateTempSubdirectory($"ace_update_{resultado.VersaoDisponivel}_").FullName;
        var nomeZip = Path.GetFileName(string.IsNullOrWhiteSpace(resultado.NomeAsset) ? "ACE-update.zip" : resultado.NomeAsset);
        var caminhoZip = Path.Combine(staging, nomeZip);

        try
        {
            await _github.BaixarArquivoSeguroAsync(
                resultado.UrlDownload,
                caminhoZip,
                (f, m) => aoProgredir?.Invoke(Math.Clamp(f * 0.75, 0.0, 0.75), m),
                ct).ConfigureAwait(false);

            aoProgredir?.Invoke(0.82, "Verificando assinatura criptográfica SHA-256...");
            if (!GithubReleaseAdapter.VerificarSha256(caminhoZip, resultado.Sha256Esperado))
            {
                throw new InvalidOperationException("Falha na verificação SHA-256. O download foi descartado.");
            }

            aoProgredir?.Invoke(0.92, "Extraindo pacote de atualização...");
            var pastaBruta = Path.Combine(staging, "extraido");
            GithubReleaseAdapter.ExtrairZipSeguro(caminhoZip, pastaBruta);
            var pastaExtraida = OnedirUpdateHelper.AchatarPastaUnicaExtracao(pastaBruta);
            if (!OnedirUpdateHelper.ValidarEstruturaPacoteExtraido(pastaExtraida))
            {
                throw new InvalidOperationException("Pacote de atualização inválido: ACE.exe ausente.");
            }

            aoProgredir?.Invoke(1.0, "Pacote verificado e pronto para reiniciar.");
            return new(resultado.VersaoDisponivel, dirApp, staging, pastaExtraida, caminhoZip, resultado.Sha256Esperado);
        }
        catch
        {
            try { Directory.Delete(staging, recursive: true); } catch { }
            throw;
        }
    }

    public bool AplicarAtualizacaoAce(PlanoAplicacaoAtualizacao plano)
    {
        var ps1 = OnedirUpdateHelper.GerarScriptSubstituicaoPs1(plano, Environment.ProcessId);
        return OnedirUpdateHelper.DispararScriptSubstituicao(ps1);
    }

    public Task<string> AtualizarTradutorAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default)
        => _installer.BaixarTradutorAsync(aoProgredir, ct);

    private string ResolverDiretorioApp()
    {
        if (!string.IsNullOrWhiteSpace(_diretorioAppOverride))
        {
            return Path.GetFullPath(_diretorioAppOverride);
        }
        var proc = Environment.ProcessPath;
        return !string.IsNullOrWhiteSpace(proc)
            ? Path.GetDirectoryName(Path.GetFullPath(proc)) ?? AppContext.BaseDirectory
            : AppContext.BaseDirectory;
    }

    private static string ResumirNotas(string? body)
    {
        var texto = (body ?? string.Empty).Trim();
        return texto.Length <= 500 ? texto : $"{texto[..497]}...";
    }

    private static (string Codigo, string Mensagem) ResumirErroHttp(Exception ex) => ex switch
    {
        HttpRequestException { StatusCode: HttpStatusCode.NotFound } => ("sem_release", "Nenhuma release pública disponível."),
        HttpRequestException { StatusCode: HttpStatusCode.Forbidden or HttpStatusCode.TooManyRequests } => ("rate_limit", "Limite de consultas da API do GitHub atingido."),
        _ => ("erro_rede", ex.Message),
    };
}
