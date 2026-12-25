using System.Collections.ObjectModel;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Snapshot imutável com bytes reais ocupados por obra e episódio na Biblioteca.</summary>
public sealed record SnapshotEspacoWatchlist
{
    public IReadOnlyDictionary<int, long> BytesPorObra { get; }
    public IReadOnlyDictionary<int, long> BytesAssistidosPorObra { get; }
    public IReadOnlyDictionary<string, long> BytesPorEpisodio { get; }

    public SnapshotEspacoWatchlist(
        IDictionary<int, long> bytesPorObra,
        IDictionary<int, long> bytesAssistidosPorObra,
        IDictionary<string, long> bytesPorEpisodio)
    {
        BytesPorObra = new ReadOnlyDictionary<int, long>(new Dictionary<int, long>(bytesPorObra));
        BytesAssistidosPorObra = new ReadOnlyDictionary<int, long>(new Dictionary<int, long>(bytesAssistidosPorObra));
        BytesPorEpisodio = new ReadOnlyDictionary<string, long>(new Dictionary<string, long>(bytesPorEpisodio));
    }
}

/// <summary>Resumo imutável da limpeza de vídeos de episódios já assistidos de uma obra.</summary>
public sealed record ResultadoLimpezaAssistidos(
    int AnilistId,
    int ArquivosRemovidos = 0,
    long BytesLiberados = 0,
    string Mensagem = "");

/// <summary>Mede espaço real em disco deduplicando hardlinks e limpa vídeos assistidos com segurança.</summary>
public sealed class StorageStatsService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private IDownloaderPort? _downloader;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public StorageStatsService(
        IRepositoryPort repo,
        IDownloaderPort? downloader,
        IFileSystemPort fileSystem,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _downloader = downloader;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirDownloader(IDownloaderPort? downloader) => _downloader = downloader;

    public void DefinirLibraryDir(string libraryDir) => _libraryDir = libraryDir;

    public void DefinirTempDownloadsDir(string? tempDownloadsDir) => _tempDownloadsDir = tempDownloadsDir;

    public SnapshotEspacoWatchlist CalcularEspacoObras(
        IReadOnlyDictionary<int, IReadOnlyList<TrackedEpisode>> episodiosPorObra)
    {
        var bytesPorObra = new Dictionary<int, long>();
        var bytesAssistidosPorObra = new Dictionary<int, long>();
        var bytesPorEpisodio = new Dictionary<string, long>(StringComparer.Ordinal);
        var inodesVistosGlobal = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var (aid, listaEps) in episodiosPorObra)
        {
            long totalObra = 0;
            long totalAssistidos = 0;
            var inodesObra = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var inodesAssistidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            foreach (var ep in listaEps)
            {
                var caminho = ep.ProcessedFilePath;
                if (string.IsNullOrWhiteSpace(caminho))
                {
                    continue;
                }
                if (!string.IsNullOrWhiteSpace(_libraryDir)
                    && CaminhosPipeline.EstaEmPastaTempDownloads(caminho, _libraryDir, _tempDownloadsDir))
                {
                    continue;
                }
                if (!_fs.ArquivoExiste(caminho))
                {
                    continue;
                }

                var tam = Math.Max(0, _fs.ObterTamanhoArquivo(caminho));
                bytesPorEpisodio[ep.EpisodeId] = tam;

                var chave = _fs.ObterChaveInode(caminho) ?? $"path:{Path.GetFullPath(caminho)}";
                if (inodesObra.Add(chave) && inodesVistosGlobal.Add(chave))
                {
                    totalObra += tam;
                }
                if (ep.IsWatched && inodesAssistidos.Add(chave))
                {
                    totalAssistidos += tam;
                }
            }

            bytesPorObra[aid] = totalObra;
            bytesAssistidosPorObra[aid] = totalAssistidos;
        }

        return new SnapshotEspacoWatchlist(bytesPorObra, bytesAssistidosPorObra, bytesPorEpisodio);
    }

    public async Task<ResultadoLimpezaAssistidos> LimparAssistidosObraAsync(
        int anilistId,
        Action<string>? encerrarPlayerCallback = null,
        CancellationToken ct = default)
    {
        var assistidos = _repo.ListarEpisodios(anilistId)
            .Where(ep => ep.IsWatched && (!string.IsNullOrWhiteSpace(ep.ProcessedFilePath) || !string.IsNullOrWhiteSpace(ep.RawFilePath)))
            .ToList();

        if (assistidos.Count == 0)
        {
            return new ResultadoLimpezaAssistidos(
                anilistId,
                Mensagem: "Nenhum episódio assistido com arquivo para limpar.");
        }

        var idsLimpando = assistidos.Select(e => e.EpisodeId).ToHashSet(StringComparer.Ordinal);
        var removidos = 0;
        long bytesLiberados = 0;
        var hashesRemovidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var rawsProcessados = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var ep in assistidos)
        {
            encerrarPlayerCallback?.Invoke(ep.EpisodeId);
            var (qtdRem, tamRem) = RemoverProcessadoEpisodio(ep);
            removidos += qtdRem;
            bytesLiberados += tamRem;

            var limparRaw = await LimparTorrentETempEpisodioAsync(
                ep, idsLimpando, hashesRemovidos, rawsProcessados, ct).ConfigureAwait(false);
            _repo.LimparArquivoProcessado(ep.EpisodeId, limparRaw);
        }

        LimparPastasTempVaziasObra(anilistId);
        var msg = $"Limpeza concluída: {removidos} arquivo(s) removido(s), {Formatadores.FormatarTamanhoBytes(bytesLiberados)} liberado(s).";
        return new ResultadoLimpezaAssistidos(anilistId, removidos, bytesLiberados, msg);
    }

    private (int Removidos, long Bytes) RemoverProcessadoEpisodio(TrackedEpisode ep)
    {
        var proc = ep.ProcessedFilePath;
        if (string.IsNullOrWhiteSpace(proc) || string.IsNullOrWhiteSpace(_libraryDir))
        {
            return (0, 0);
        }
        if (!CaminhosPipeline.PodeModificarArquivoBiblioteca(proc, ep.RawFilePath, _libraryDir, _tempDownloadsDir).PodeModificar
            || !_fs.ArquivoExiste(proc))
        {
            return (0, 0);
        }
        try
        {
            var tam = Math.Max(0, _fs.ObterTamanhoArquivo(proc));
            _fs.RemoverArquivo(proc);
            return (1, tam);
        }
        catch
        {
            return (0, 0);
        }
    }

    private async Task<bool> LimparTorrentETempEpisodioAsync(
        TrackedEpisode ep,
        IReadOnlySet<string> idsLimpando,
        HashSet<string> hashesRemovidos,
        HashSet<string> rawsProcessados,
        CancellationToken ct)
    {
        var thNorm = (ep.TorrentHash ?? string.Empty).Trim().ToLowerInvariant();
        var rawNorm = string.IsNullOrWhiteSpace(ep.RawFilePath) ? string.Empty : Path.GetFullPath(ep.RawFilePath);
        var thAlvo = !string.IsNullOrEmpty(thNorm) && !hashesRemovidos.Contains(thNorm) ? ep.TorrentHash : null;
        var rawAlvo = !string.IsNullOrEmpty(rawNorm) && !rawsProcessados.Contains(rawNorm) ? ep.RawFilePath : null;
        if ((thAlvo is null && rawAlvo is null) || string.IsNullOrWhiteSpace(_libraryDir))
        {
            return false;
        }

        var (limpou, bloqueado) = await LimpezaDownloadsHelper.RemoverTorrentETempSeExclusivoAsync(
            _repo,
            _downloader,
            _fs,
            thAlvo ?? ep.TorrentHash,
            rawAlvo,
            _libraryDir,
            _tempDownloadsDir,
            ignorarEpisodeIds: idsLimpando,
            downloaderJaAcionado: hashesRemovidos.Contains(thNorm),
            ct: ct).ConfigureAwait(false);

        if (bloqueado || !limpou)
        {
            return false;
        }
        if (!string.IsNullOrEmpty(thNorm))
        {
            hashesRemovidos.Add(thNorm);
        }
        if (!string.IsNullOrEmpty(rawNorm))
        {
            rawsProcessados.Add(rawNorm);
        }
        return true;
    }

    private void LimparPastasTempVaziasObra(int anilistId)
    {
        var obra = _repo.ObterObra(anilistId);
        if (obra is null || string.IsNullOrWhiteSpace(_libraryDir))
        {
            return;
        }
        var raizesTemp = CaminhosPipeline.ListarRaizesTempDownloads(_libraryDir, _tempDownloadsDir);
        var pastaObra = CaminhosPipeline.SanitizarNomePasta(obra.CanonicalTitle);
        foreach (var raiz in raizesTemp)
        {
            LimpezaDownloadsHelper.LimparPastasVaziasTemp(_fs, Path.Combine(raiz, pastaObra), raizesTemp);
        }
    }
}
