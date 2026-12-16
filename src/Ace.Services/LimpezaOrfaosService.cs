using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Diagnostica uso real de disco (deduplicado por inode) e remove apenas sobras seguras.</summary>
public sealed class LimpezaOrfaosService
{
    private static readonly HashSet<string> ExtensoesMidiaOrfaos = new(StringComparer.OrdinalIgnoreCase)
    {
        ".mkv", ".mp4", ".avi", ".mov", ".webm", ".srt", ".ass",
    };

    private static readonly HashSet<string> ExtensoesIncompletas = new(StringComparer.OrdinalIgnoreCase)
    {
        ".!qb", ".part", ".tmp",
    };

    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private IDownloaderPort? _downloader;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public LimpezaOrfaosService(
        IRepositoryPort repo,
        IFileSystemPort fileSystem,
        string libraryDir,
        IDownloaderPort? downloader = null,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _downloader = downloader;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public void DefinirDownloader(IDownloaderPort? downloader) => _downloader = downloader;

    public async Task<DiagnosticoArmazenamentoDisco> InspecionarDiscoAsync(CancellationToken ct = default)
    {
        var tempPrincipal = CaminhosPipeline.ObterPastaTempDownloads(_libraryDir, tempDownloadsDir: _tempDownloadsDir);
        var raizesTemp = CaminhosPipeline.ListarRaizesTempDownloads(_libraryDir, _tempDownloadsDir);
        var protecao = ColetarProtecaoAtiva();

        var (bytesBib, inodesBib, orfaosBib) = EscanearBiblioteca(_libraryDir, raizesTemp, protecao);
        var (bytesDl, _, bytesHardlinks) = MedirDownloadsDeduplicado(raizesTemp, inodesBib);
        var sobrasTemp = ListarCandidatosSobrasTemp(raizesTemp, protecao);
        var bytesSobras = CalcularBytesUnicos(sobrasTemp.Select(s => s.Caminho));
        var qtdAssist = sobrasTemp.Count(s => s.EpisodiosAssistidos.Count > 0);
        var bytesAssist = CalcularBytesUnicos(sobrasTemp.Where(s => s.EpisodiosAssistidos.Count > 0).Select(s => s.Caminho));
        var qtdOrfTemp = sobrasTemp.Count(s => s.EpisodiosAssistidos.Count == 0);
        var bytesOrfTemp = CalcularBytesUnicos(sobrasTemp.Where(s => s.EpisodiosAssistidos.Count == 0).Select(s => s.Caminho));
        var bytesOrfBib = CalcularBytesUnicos(orfaosBib);
        var hashesOrfaos = await IdentificarTorrentsOrfaosAsync(protecao.HashesAtivos, ct).ConfigureAwait(false);

        var tempLegado = string.IsNullOrWhiteSpace(_libraryDir)
            ? string.Empty
            : CaminhosPipeline.ObterPastaTempDownloadsLegada(_libraryDir);
        var possuiTempLegado = !string.IsNullOrWhiteSpace(tempLegado)
            && !string.Equals(Path.GetFullPath(tempLegado), Path.GetFullPath(tempPrincipal), StringComparison.OrdinalIgnoreCase)
            && _fs.DiretorioExiste(tempLegado);

        var raizVolume = !string.IsNullOrWhiteSpace(_libraryDir) ? _libraryDir : tempPrincipal;
        var bytesLivres = _fs.ObterEspacoLivreBytes(raizVolume);

        return new DiagnosticoArmazenamentoDisco(
            BytesBiblioteca: bytesBib,
            BytesDownloads: bytesDl,
            BytesLivresVolume: bytesLivres,
            QtdSobras: sobrasTemp.Count,
            BytesSobras: bytesSobras,
            QtdTorrentsOrfaos: hashesOrfaos.Count,
            BytesHardlinksCompartilhados: bytesHardlinks,
            PastaBiblioteca: _libraryDir,
            PastaTempDownloads: tempPrincipal,
            QuantidadeSobrasTempAssistidos: qtdAssist,
            BytesSobrasTempAssistidos: bytesAssist,
            QuantidadeOrfaosTemp: qtdOrfTemp,
            BytesOrfaosTemp: bytesOrfTemp,
            QuantidadeOrfaosBiblioteca: orfaosBib.Count,
            BytesOrfaosBiblioteca: bytesOrfBib,
            PossuiTempLegado: possuiTempLegado);
    }

    public Task<ResultadoLimpezaSobrasDisco> LimparSobrasAsync(
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default) =>
        LimparSobrasAsync(
            incluirSobrasTemp: true,
            incluirOrfaosBiblioteca: false,
            removerTorrentsOrfaos: removerTorrentsOrfaos,
            ct: ct);

    public async Task<ResultadoLimpezaSobrasDisco> LimparSobrasAsync(
        bool incluirSobrasTemp,
        bool incluirOrfaosBiblioteca,
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default)
    {
        var raizesTemp = CaminhosPipeline.ListarRaizesTempDownloads(_libraryDir, _tempDownloadsDir);
        var protecao = ColetarProtecaoAtiva();
        var erros = new List<string>();
        var arquivosRemovidos = 0;
        var arquivosBibRemovidos = 0;
        var torrentsRemovidos = 0;
        long bytesLiberados = 0;
        long bytesBibLiberados = 0;
        var pastasRemovidas = 0;
        var episodiosAtualizados = 0;
        var bloqueados = 0;

        if (incluirSobrasTemp)
        {
            if (removerTorrentsOrfaos && _downloader is not null)
            {
                var hashesOrfaos = await IdentificarTorrentsOrfaosAsync(protecao.HashesAtivos, ct).ConfigureAwait(false);
                foreach (var (hash, epIdsAssistidos) in hashesOrfaos)
                {
                    ct.ThrowIfCancellationRequested();
                    try
                    {
                        var (liberado, bloqueado) = await LimpezaDownloadsHelper.RemoverTorrentETempSeExclusivoAsync(
                            _repo, _downloader, _fs, hash, rawFilePath: null,
                            _libraryDir, _tempDownloadsDir, ignorarEpisodeIds: epIdsAssistidos, ct: ct)
                            .ConfigureAwait(false);
                        if (liberado && !bloqueado)
                        {
                            torrentsRemovidos++;
                        }
                    }
                    catch (Exception ex)
                    {
                        erros.Add($"Torrent {hash}: {ex.Message}");
                    }
                }
            }

            foreach (var cand in ListarCandidatosSobrasTemp(raizesTemp, protecao))
            {
                ct.ThrowIfCancellationRequested();
                if (!_fs.ArquivoExiste(cand.Caminho))
                {
                    continue;
                }
                var tam = Math.Max(0, _fs.ObterTamanhoArquivo(cand.Caminho));
                if (TentarRemoverArquivo(cand.Caminho, erros, ref bloqueados))
                {
                    arquivosRemovidos++;
                    bytesLiberados += tam;
                    episodiosAtualizados += LimparPonteirosEpisodios(cand.EpisodiosAssistidos);
                }
            }

            pastasRemovidas += RemoverSubpastasVazias(raizesTemp);
        }

        if (incluirOrfaosBiblioteca && !string.IsNullOrWhiteSpace(_libraryDir))
        {
            var (_, _, orfaosBib) = EscanearBiblioteca(_libraryDir, raizesTemp, protecao);
            foreach (var arq in orfaosBib)
            {
                ct.ThrowIfCancellationRequested();
                if (!CaminhosPipeline.EstaDentroDe(arq, _libraryDir)
                    || !ExtensoesMidiaOrfaos.Contains(Path.GetExtension(arq))
                    || !_fs.ArquivoExiste(arq))
                {
                    continue;
                }
                var tam = Math.Max(0, _fs.ObterTamanhoArquivo(arq));
                if (TentarRemoverArquivo(arq, erros, ref bloqueados))
                {
                    arquivosRemovidos++;
                    arquivosBibRemovidos++;
                    bytesLiberados += tam;
                    bytesBibLiberados += tam;
                }
            }
            pastasRemovidas += RemoverSubpastasVazias([_libraryDir]);
        }

        var msg = FormatarMensagemLimpeza(arquivosRemovidos, torrentsRemovidos, bytesLiberados, bloqueados);
        return new ResultadoLimpezaSobrasDisco(
            ArquivosRemovidos: arquivosRemovidos,
            TorrentsRemovidos: torrentsRemovidos,
            BytesLiberados: bytesLiberados,
            PastasVaziasRemovidas: pastasRemovidas,
            Erros: erros,
            EpisodiosAtualizados: episodiosAtualizados,
            Bloqueados: bloqueados,
            Mensagem: msg,
            ArquivosBibliotecaRemovidos: arquivosBibRemovidos,
            BytesBibliotecaLiberados: bytesBibLiberados);
    }

    private int LimparPonteirosEpisodios(IReadOnlyList<TrackedEpisode> episodios)
    {
        var atualizados = 0;
        foreach (var ep in episodios)
        {
            var temBib = !string.IsNullOrWhiteSpace(ep.ProcessedFilePath) && _fs.ArquivoExiste(ep.ProcessedFilePath);
            _repo.LimparArquivoProcessado(ep.EpisodeId, limparRaw: true);
            if (temBib)
            {
                _repo.SalvarEpisodio(ep with { RawFilePath = null, TorrentHash = null });
            }
            atualizados++;
        }
        return atualizados;
    }

    private bool TentarRemoverArquivo(string caminho, List<string> erros, ref int bloqueados)
    {
        try
        {
            _fs.RemoverArquivo(caminho);
            return true;
        }
        catch (Exception ex) when (ex is UnauthorizedAccessException or IOException)
        {
            bloqueados++;
            return false;
        }
        catch (Exception ex)
        {
            erros.Add($"{Path.GetFileName(caminho)}: {ex.Message}");
            return false;
        }
    }

    private int RemoverSubpastasVazias(IReadOnlyList<string> raizes)
    {
        var removidas = 0;
        foreach (var raiz in raizes)
        {
            var subdirs = _fs.ListarSubdiretoriosRecursivo(raiz).OrderByDescending(p => p.Length);
            foreach (var dir in subdirs)
            {
                if (_fs.DiretorioExiste(dir) && _fs.DiretorioEstaVazio(dir))
                {
                    _fs.RemoverDiretorio(dir);
                    removidas++;
                }
            }
        }
        return removidas;
    }

    private static string FormatarMensagemLimpeza(int arquivos, int torrents, long bytes, int bloqueados)
    {
        if (arquivos == 0 && torrents == 0 && bloqueados == 0)
        {
            return "Nenhuma sobra removível foi encontrada.";
        }
        var baseMsg = $"Limpeza concluída: {arquivos} arquivo(s) e {torrents} torrent(s) removido(s) ({Formatadores.FormatarTamanhoBytes(bytes)} liberados).";
        return bloqueados > 0
            ? $"{baseMsg} {bloqueados} arquivo(s) em uso foram ignorados."
            : baseMsg;
    }

    private ProtecaoAtiva ColetarProtecaoAtiva()
    {
        var obras = _repo.ListarObras();
        var anilistAtivos = obras.Select(o => o.AnilistId).ToHashSet();
        var pastasAtivas = string.IsNullOrWhiteSpace(_libraryDir)
            ? Array.Empty<string>()
            : obras.Select(o => Path.Combine(_libraryDir, CaminhosPipeline.SanitizarNomePasta(o.CanonicalTitle))).ToArray();

        var hashesAtivos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var caminhosAtivos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var inodesAtivos = new HashSet<string>(StringComparer.Ordinal);
        var caminhosBib = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var inodesBib = new HashSet<string>(StringComparer.Ordinal);
        var watchedPorTemp = new Dictionary<string, List<TrackedEpisode>>(StringComparer.OrdinalIgnoreCase);

        foreach (var ep in _repo.ListarEpisodios())
        {
            var ativo = !ep.IsWatched && ep.Status != EpisodeStatus.Assistido;
            var procEmTemp = !string.IsNullOrWhiteSpace(ep.ProcessedFilePath)
                && CaminhosPipeline.EstaEmPastaTempDownloads(ep.ProcessedFilePath, _libraryDir, _tempDownloadsDir);

            if ((ativo || procEmTemp) && !string.IsNullOrWhiteSpace(ep.TorrentHash))
            {
                hashesAtivos.Add(ep.TorrentHash.Trim());
            }

            if (ativo || procEmTemp)
            {
                RegistrarCaminhoProtegido(ep.RawFilePath, caminhosAtivos, inodesAtivos);
                RegistrarCaminhoProtegido(ep.ProcessedFilePath, caminhosAtivos, inodesAtivos);
            }

            if (ativo || procEmTemp || anilistAtivos.Contains(ep.AnilistId))
            {
                RegistrarCaminhoProtegido(ep.RawFilePath, caminhosBib, inodesBib);
                RegistrarCaminhoProtegido(ep.ProcessedFilePath, caminhosBib, inodesBib);
            }

            if (!ativo && !procEmTemp && !string.IsNullOrWhiteSpace(ep.RawFilePath))
            {
                var normRaw = Path.GetFullPath(ep.RawFilePath);
                if (!watchedPorTemp.TryGetValue(normRaw, out var lista))
                {
                    lista = [];
                    watchedPorTemp[normRaw] = lista;
                }
                lista.Add(ep);
            }
        }

        return new ProtecaoAtiva(hashesAtivos, caminhosAtivos, inodesAtivos, caminhosBib, inodesBib, pastasAtivas, watchedPorTemp);
    }

    private void RegistrarCaminhoProtegido(string? caminho, ISet<string> caminhos, ISet<string> inodes)
    {
        if (string.IsNullOrWhiteSpace(caminho))
        {
            return;
        }
        var norm = Path.GetFullPath(caminho);
        caminhos.Add(norm);
        if (_fs.ArquivoExiste(norm))
        {
            var inode = _fs.ObterChaveInode(norm);
            if (!string.IsNullOrWhiteSpace(inode))
            {
                inodes.Add(inode);
            }
        }
    }

    private (long TotalBytes, HashSet<string> Inodes, List<string> Orfaos) EscanearBiblioteca(
        string raiz,
        IReadOnlyList<string> raizesTemp,
        ProtecaoAtiva protecao)
    {
        var inodes = new HashSet<string>(StringComparer.Ordinal);
        var orfaos = new List<string>();
        long total = 0;
        if (string.IsNullOrWhiteSpace(raiz))
        {
            return (0, inodes, orfaos);
        }

        foreach (var arq in _fs.ListarArquivosRecursivo(raiz))
        {
            if (raizesTemp.Any(t => CaminhosPipeline.EstaDentroDe(arq, t)))
            {
                continue;
            }
            var chave = _fs.ObterChaveInode(arq) ?? $"path:{Path.GetFullPath(arq)}";
            if (inodes.Add(chave))
            {
                total += Math.Max(0, _fs.ObterTamanhoArquivo(arq));
            }
            if (!ArquivoBibliotecaProtegido(arq, chave, protecao))
            {
                orfaos.Add(Path.GetFullPath(arq));
            }
        }
        return (total, inodes, orfaos);
    }

    private static bool ArquivoBibliotecaProtegido(string caminho, string chaveInode, ProtecaoAtiva protecao)
    {
        if (!ExtensoesMidiaOrfaos.Contains(Path.GetExtension(caminho)))
        {
            return true;
        }
        var norm = Path.GetFullPath(caminho);
        if (protecao.CaminhosBibProtegidos.Contains(norm) || protecao.InodesBibProtegidos.Contains(chaveInode))
        {
            return true;
        }
        return protecao.PastasObrasAtivas.Any(pasta => CaminhosPipeline.EstaDentroDe(norm, pasta));
    }

    private (long TotalBytes, HashSet<string> Inodes, long BytesHardlinks) MedirDownloadsDeduplicado(
        IReadOnlyList<string> raizes,
        IReadOnlySet<string> inodesBiblioteca)
    {
        var inodes = new HashSet<string>(StringComparer.Ordinal);
        long total = 0;
        long compartilhados = 0;
        foreach (var raiz in raizes)
        {
            foreach (var arq in _fs.ListarArquivosRecursivo(raiz))
            {
                var chave = _fs.ObterChaveInode(arq) ?? $"path:{Path.GetFullPath(arq)}";
                if (!inodes.Add(chave))
                {
                    continue;
                }
                var tam = Math.Max(0, _fs.ObterTamanhoArquivo(arq));
                total += tam;
                if (inodesBiblioteca.Contains(chave))
                {
                    compartilhados += tam;
                }
            }
        }
        return (total, inodes, compartilhados);
    }

    private List<CandidatoSobraTemp> ListarCandidatosSobrasTemp(IReadOnlyList<string> raizes, ProtecaoAtiva protecao)
    {
        var sobras = new List<CandidatoSobraTemp>();
        foreach (var raiz in raizes)
        {
            foreach (var arq in _fs.ListarArquivosRecursivo(raiz))
            {
                if (ExtensoesIncompletas.Contains(Path.GetExtension(arq)))
                {
                    continue;
                }
                var norm = Path.GetFullPath(arq);
                if (protecao.CaminhosAtivos.Contains(norm))
                {
                    continue;
                }
                var inode = _fs.ObterChaveInode(norm);
                if (!string.IsNullOrWhiteSpace(inode) && protecao.InodesAtivos.Contains(inode))
                {
                    continue;
                }
                var epsWatched = protecao.WatchedPorTempPath.TryGetValue(norm, out var lista)
                    ? (IReadOnlyList<TrackedEpisode>)lista
                    : Array.Empty<TrackedEpisode>();
                if (epsWatched.Any(ep => !string.IsNullOrWhiteSpace(ep.TorrentHash)
                    && protecao.HashesAtivos.Contains(ep.TorrentHash.Trim())))
                {
                    continue;
                }
                sobras.Add(new CandidatoSobraTemp(norm, epsWatched));
            }
        }
        return sobras;
    }

    private long CalcularBytesUnicos(IEnumerable<string> arquivos)
    {
        var vistos = new HashSet<string>(StringComparer.Ordinal);
        long total = 0;
        foreach (var arq in arquivos)
        {
            var chave = _fs.ObterChaveInode(arq) ?? $"path:{Path.GetFullPath(arq)}";
            if (vistos.Add(chave))
            {
                total += Math.Max(0, _fs.ObterTamanhoArquivo(arq));
            }
        }
        return total;
    }

    private async Task<Dictionary<string, HashSet<string>>> IdentificarTorrentsOrfaosAsync(
        IReadOnlySet<string> hashesProtegidos,
        CancellationToken ct)
    {
        var candidatos = new Dictionary<string, HashSet<string>>(StringComparer.OrdinalIgnoreCase);
        if (_downloader is null)
        {
            return candidatos;
        }

        foreach (var ep in _repo.ListarEpisodios())
        {
            if (string.IsNullOrWhiteSpace(ep.TorrentHash))
            {
                continue;
            }
            var hash = ep.TorrentHash.Trim();
            if (hashesProtegidos.Contains(hash))
            {
                continue;
            }
            if (!candidatos.TryGetValue(hash, out var ids))
            {
                ids = new HashSet<string>(StringComparer.Ordinal);
                candidatos[hash] = ids;
            }
            ids.Add(ep.EpisodeId);
        }

        if (candidatos.Count == 0)
        {
            return candidatos;
        }

        var status = await _downloader.ObterStatusTorrentsEmLoteAsync(candidatos.Keys, ct).ConfigureAwait(false);
        return candidatos
            .Where(kv => status.ContainsKey(kv.Key))
            .ToDictionary(kv => kv.Key, kv => kv.Value, StringComparer.OrdinalIgnoreCase);
    }

    private sealed record CandidatoSobraTemp(string Caminho, IReadOnlyList<TrackedEpisode> EpisodiosAssistidos);

    private sealed record ProtecaoAtiva(
        HashSet<string> HashesAtivos,
        HashSet<string> CaminhosAtivos,
        HashSet<string> InodesAtivos,
        HashSet<string> CaminhosBibProtegidos,
        HashSet<string> InodesBibProtegidos,
        string[] PastasObrasAtivas,
        Dictionary<string, List<TrackedEpisode>> WatchedPorTempPath);
}
