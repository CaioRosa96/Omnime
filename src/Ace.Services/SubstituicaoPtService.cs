using System.Text.RegularExpressions;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Gerencia busca, download paralelo e substituição atômica de episódios TDL por versões PT nativas.</summary>
public sealed class SubstituicaoPtService
{
    private static readonly Regex RePadraoPt = new(
        @"(?i)\b(pt[-_]?br|portugu[eê]s|legendado|multi[-_]?sub)\b|\[pt[-_]?br\]|\[legendado\]",
        RegexOptions.Compiled);

    private sealed record RegistroSubstituicao(
        string InfoHash,
        string? HashAnterior,
        string? ArquivoAntigo);

    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private readonly Dictionary<string, RegistroSubstituicao> _ativas = new(StringComparer.Ordinal);
    private readonly Lock _sync = new();
    private IIndexerPort _indexer;
    private IDownloaderPort _downloader;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public SubstituicaoPtService(
        IRepositoryPort repo,
        IIndexerPort indexer,
        IDownloaderPort downloader,
        IFileSystemPort fileSystem,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _indexer = indexer;
        _downloader = downloader;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirLibraryDir(string novoDir) => _libraryDir = Path.GetFullPath(novoDir);

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public void DefinirDownloader(IDownloaderPort downloader) => _downloader = downloader;

    public void DefinirIndexer(IIndexerPort indexer) => _indexer = indexer;

    public bool EstaEmSubstituicao(string episodeId)
    {
        lock (_sync) { return _ativas.ContainsKey(episodeId); }
    }

    public async Task<(ReleaseCandidate? Candidato, string? Erro)> BuscarReleasePtAsync(
        string episodeId,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null)
        {
            return (null, "Episódio não encontrado no banco de dados.");
        }

        var obra = _repo.ObterObra(ep.AnilistId);
        var canonical = obra?.CanonicalTitle ?? $"Anime {ep.AnilistId}";
        var aliases = _repo.ObterAliases(ep.AnilistId);
        var profile = obra?.Profile ?? new SearchProfile();

        _repo.SalvarEpisodio(ep with { EmSubstituicao = true });

        var candidatos = new List<ReleaseCandidate>();
        string[] termos = [$"{canonical} pt-br", $"{canonical} legendado", $"{canonical} portugues", canonical];
        foreach (var termo in termos)
        {
            ct.ThrowIfCancellationRequested();
            var encontrados = await _indexer.BuscarPorTermoAsync(termo, 50, ct).ConfigureAwait(false);
            candidatos = SeletorReleasesService.AcumularCandidatosUnicos(
                candidatos,
                encontrados,
                r => r.HasPtSub || r.HasMultiSub || RePadraoPt.IsMatch(r.RawTitle));
        }

        var (melhor, _) = SeletorReleasesService.RanquearMelhorRelease(
            candidatos, canonical, aliases, ep.EpisodeNumber, profile);
        if (melhor is not null && !string.IsNullOrWhiteSpace(melhor.MagnetUrl))
        {
            return (melhor, null);
        }

        _repo.SalvarEpisodio(ep with { EmSubstituicao = false });
        return (null, "Nenhum release com legenda em português foi encontrado para este episódio.");
    }

    public async Task<TrackedEpisode?> IniciarSubstituicaoAsync(
        string episodeId,
        ReleaseCandidate release,
        CancellationToken ct = default)
    {
        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null)
        {
            return null;
        }

        var obra = _repo.ObterObra(ep.AnilistId);
        var canonical = obra?.CanonicalTitle ?? $"Anime {ep.AnilistId}";
        var pastaTemp = CaminhosPipeline.ObterPastaTempDownloads(_libraryDir, canonical, _tempDownloadsDir);
        _fs.GarantirDiretorio(pastaTemp);

        var infoHash = await _downloader.AdicionarTorrentAsync(release.MagnetUrl, pastaTemp, null, ct).ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(infoHash))
        {
            var restaurado = ep with { EmSubstituicao = false, ErrorMessage = "Falha ao adicionar torrent PT." };
            _repo.SalvarEpisodio(restaurado);
            return restaurado;
        }

        lock (_sync)
        {
            _ativas[episodeId] = new RegistroSubstituicao(infoHash, ep.TorrentHash, ep.ProcessedFilePath);
        }

        var atualizado = ep with { EmSubstituicao = true, TorrentHash = infoHash, ErrorMessage = null };
        _repo.SalvarEpisodio(atualizado);
        return atualizado;
    }

    public async Task<TrackedEpisode?> CancelarSubstituicaoAsync(
        string episodeId,
        CancellationToken ct = default)
    {
        RegistroSubstituicao? reg;
        lock (_sync)
        {
            _ativas.Remove(episodeId, out reg);
        }

        if (reg is not null && !string.IsNullOrWhiteSpace(reg.InfoHash)
            && !HashCompartilhadoPorOutroEpisodio(episodeId, reg.InfoHash))
        {
            try
            {
                await _downloader.RemoverTorrentAsync(reg.InfoHash, apagarDados: true, ct).ConfigureAwait(false);
            }
            catch
            {
                // Não bloqueia cancelamento caso o qBittorrent esteja offline.
            }
        }

        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null)
        {
            return null;
        }

        var hashRestaurado = reg is not null ? reg.HashAnterior : ep.TorrentHash;
        var restaurado = ep with { EmSubstituicao = false, TorrentHash = hashRestaurado };
        _repo.SalvarEpisodio(restaurado);
        return restaurado;
    }

    public TrackedEpisode? FinalizarSubstituicao(string episodeId, string novoVideoPath)
    {
        if (string.IsNullOrWhiteSpace(novoVideoPath)
            || !_fs.ArquivoExiste(novoVideoPath)
            || _fs.ObterTamanhoArquivo(novoVideoPath) <= 0)
        {
            return CancelarSubstituicaoAsync(episodeId).GetAwaiter().GetResult();
        }

        var ep = _repo.ObterEpisodio(episodeId);
        if (ep is null)
        {
            return null;
        }

        var obra = _repo.ObterObra(ep.AnilistId);
        var canonical = obra?.CanonicalTitle ?? $"Anime {ep.AnilistId}";
        var pastaDestino = Path.Combine(_libraryDir, CaminhosPipeline.SanitizarNomePasta(canonical));
        _fs.GarantirDiretorio(pastaDestino);
        var destinoFinal = Path.Combine(pastaDestino, Path.GetFileName(novoVideoPath));

        try
        {
            if (!_fs.CriarHardlinkOuCopiar(novoVideoPath, destinoFinal)
                || !_fs.ArquivoExiste(destinoFinal)
                || _fs.ObterTamanhoArquivo(destinoFinal) <= 0)
            {
                return CancelarSubstituicaoAsync(episodeId).GetAwaiter().GetResult();
            }
        }
        catch
        {
            return CancelarSubstituicaoAsync(episodeId).GetAwaiter().GetResult();
        }

        var arquivoAntigo = ep.ProcessedFilePath;
        if (!string.IsNullOrWhiteSpace(arquivoAntigo)
            && _fs.ArquivoExiste(arquivoAntigo)
            && !string.Equals(Path.GetFullPath(arquivoAntigo), Path.GetFullPath(destinoFinal), StringComparison.OrdinalIgnoreCase)
            && CaminhosPipeline.PodeModificarArquivoBiblioteca(arquivoAntigo, ep.RawFilePath, _libraryDir, _tempDownloadsDir).PodeModificar)
        {
            try { _fs.RemoverArquivo(arquivoAntigo); }
            catch { /* Mantém sucesso caso arquivo antigo esteja aberto no player. */ }
        }

        lock (_sync) { _ativas.Remove(episodeId); }

        var epFinal = ep with
        {
            ProcessedFilePath = destinoFinal,
            FonteLegenda = "ORIGINAL_PT",
            EmSubstituicao = false,
            Status = ep.IsWatched ? EpisodeStatus.Assistido : EpisodeStatus.ProntoParaAssistir,
            ErrorMessage = null,
        };
        _repo.SalvarEpisodio(epFinal);
        return epFinal;
    }

    public async Task<List<TrackedEpisode>> ProcessarSubstituicoesAtivasAsync(CancellationToken ct = default)
    {
        var concluidos = new List<TrackedEpisode>();
        foreach (var ep in _repo.ListarEpisodios().Where(e => e.EmSubstituicao))
        {
            RegistroSubstituicao? reg;
            lock (_sync) { _ativas.TryGetValue(ep.EpisodeId, out reg); }

            var infoHash = reg?.InfoHash ?? ep.TorrentHash;
            if (string.IsNullOrWhiteSpace(infoHash)) { continue; }

            var obra = _repo.ObterObra(ep.AnilistId);
            var seasonNum = CoordenadorBatchesService.ObterTemporadaObra(_repo, obra);
            if (!await _downloader.EstaConcluidoParaProcessamentoAsync(infoHash, ep.EpisodeNumber, ct).ConfigureAwait(false))
            {
                continue;
            }

            var arquivoNovo = await _downloader.ObterArquivoEpisodioAsync(infoHash, ep.EpisodeNumber, seasonNum, ct).ConfigureAwait(false);
            if (string.IsNullOrWhiteSpace(arquivoNovo) || !_fs.ArquivoExiste(arquivoNovo))
            {
                continue;
            }

            var finalizado = FinalizarSubstituicao(ep.EpisodeId, arquivoNovo);
            if (finalizado is not null)
            {
                concluidos.Add(finalizado);
            }
        }
        return concluidos;
    }

    private bool HashCompartilhadoPorOutroEpisodio(string episodeId, string torrentHash)
    {
        var norm = torrentHash.Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(norm)) { return false; }
        return _repo.ListarEpisodios().Any(outro =>
            outro.EpisodeId != episodeId
            && !string.IsNullOrWhiteSpace(outro.TorrentHash)
            && string.Equals(outro.TorrentHash.Trim(), norm, StringComparison.OrdinalIgnoreCase));
    }
}
