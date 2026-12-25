using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Avalia espaço, migra Biblioteca e downloads temporários (inclusive legado) atualizando SQLite e qBittorrent.</summary>
public sealed class MigradorBibliotecaService
{
    private readonly IFileSystemPort _fs;
    private readonly IRepositoryPort _repo;
    private IDownloaderPort? _downloader;
    private string? _tempDownloadsDir;

    public MigradorBibliotecaService(
        IFileSystemPort fileSystem,
        IRepositoryPort repo,
        IDownloaderPort? downloader = null,
        string? tempDownloadsDir = null)
    {
        _fs = fileSystem;
        _repo = repo;
        _downloader = downloader;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirDownloader(IDownloaderPort? downloader) => _downloader = downloader;

    public void DefinirTempDownloadsDir(string? tempDownloadsDir) => _tempDownloadsDir = tempDownloadsDir;

    public bool PossuiArquivosParaMigrar(string? pastaOrigem)
    {
        if (string.IsNullOrWhiteSpace(pastaOrigem))
        {
            return false;
        }
        return _fs.ListarArquivosRecursivo(pastaOrigem).Count > 0;
    }

    public ResultadoMigracaoBiblioteca AvaliarEspacoMigracao(string origemDir, string destinoDir)
    {
        var tempDestino = CaminhosPipeline.ObterPastaTempDownloads(destinoDir, tempDownloadsDir: _tempDownloadsDir);
        if (string.IsNullOrWhiteSpace(origemDir) || string.IsNullOrWhiteSpace(destinoDir))
        {
            return new ResultadoMigracaoBiblioteca(
                false, false, origemDir, destinoDir, 0, 0, 0, tempDestino,
                "Informe diretórios válidos de origem e destino.");
        }

        var origAbs = Path.GetFullPath(origemDir).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        var destAbs = Path.GetFullPath(destinoDir).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);

        if (string.Equals(origAbs, destAbs, StringComparison.OrdinalIgnoreCase))
        {
            return new ResultadoMigracaoBiblioteca(
                false, true, origAbs, destAbs, 0, 0, _fs.ObterEspacoLivreBytes(destAbs), tempDestino,
                "A pasta de destino é igual à Biblioteca atual.");
        }

        if (CaminhosPipeline.EstaDentroDe(destAbs, origAbs) || CaminhosPipeline.EstaDentroDe(origAbs, destAbs))
        {
            return new ResultadoMigracaoBiblioteca(
                false, false, origAbs, destAbs, 0, 0, 0, tempDestino,
                "O destino não pode estar dentro da Biblioteca atual nem conter a origem.");
        }

        var arquivos = _fs.ListarArquivosRecursivo(origAbs);
        var tempOrig = CaminhosPipeline.ObterPastaTempDownloads(origAbs, tempDownloadsDir: _tempDownloadsDir);
        var tempEhCustomizado = !string.IsNullOrWhiteSpace(_tempDownloadsDir);
        var extraTemp = !tempEhCustomizado && !CaminhosPipeline.EstaDentroDe(tempOrig, origAbs)
            ? _fs.ListarArquivosRecursivo(tempOrig)
            : [];

        var requiredBytes = CalcularBytesUnicos(arquivos.Concat(extraTemp));
        var availableBytes = _fs.ObterEspacoLivreBytes(destAbs);
        var mesmoVolume = string.Equals(
            Path.GetPathRoot(origAbs),
            Path.GetPathRoot(destAbs),
            StringComparison.OrdinalIgnoreCase);

        var espacoOk = mesmoVolume ? availableBytes >= 0 : availableBytes >= requiredBytes;
        var msg = espacoOk
            ? $"Espaço validado: {Formatadores.FormatarTamanhoBytes(requiredBytes)} necessário(s), {Formatadores.FormatarTamanhoBytes(availableBytes)} disponível(is)."
            : $"Espaço insuficiente no volume de destino: requer {Formatadores.FormatarTamanhoBytes(requiredBytes)}, disponível {Formatadores.FormatarTamanhoBytes(availableBytes)}.";

        return new ResultadoMigracaoBiblioteca(
            espacoOk, espacoOk, origAbs, destAbs, 0, requiredBytes, availableBytes, tempDestino, msg);
    }

    public ResultadoMigracaoBiblioteca MigrarBiblioteca(string origemDir, string destinoDir)
        => MigrarBibliotecaAsync(origemDir, destinoDir).GetAwaiter().GetResult();

    public async Task<ResultadoMigracaoBiblioteca> MigrarBibliotecaAsync(
        string origemDir,
        string destinoDir,
        CancellationToken ct = default)
    {
        var avaliacao = AvaliarEspacoMigracao(origemDir, destinoDir);
        if (!avaliacao.HasEnoughSpace || !avaliacao.Success)
        {
            return avaliacao;
        }

        var origAbs = avaliacao.OldLibraryDir;
        var destAbs = avaliacao.NewLibraryDir;
        _fs.GarantirDiretorio(destAbs);

        var erros = new List<string>();
        var tempOrig = CaminhosPipeline.ObterPastaTempDownloads(origAbs, tempDownloadsDir: _tempDownloadsDir);
        var tempDest = avaliacao.TempDownloadsDir;
        var tempEhCustomizado = !string.IsNullOrWhiteSpace(_tempDownloadsDir);
        var movidos = 0;

        if (!tempEhCustomizado && !string.Equals(tempOrig, tempDest, StringComparison.OrdinalIgnoreCase))
        {
            await MoverTorrentsParaPastaAsync(tempOrig, tempDest, ct).ConfigureAwait(false);
            if (!CaminhosPipeline.EstaDentroDe(tempOrig, origAbs)
                && (_fs.DiretorioExiste(tempOrig) || _fs.ListarArquivosRecursivo(tempOrig).Count > 0))
            {
                movidos += MoverArvoreArquivos(tempOrig, tempDest, erros);
                LimparPastasVaziasOrigem(tempOrig);
            }
        }

        movidos += MoverArvoreArquivos(origAbs, destAbs, erros, pastaIgnorar: tempEhCustomizado ? null : tempOrig);
        AtualizarCaminhosEpisodios(origAbs, destAbs, tempOrig, tempDest);
        LimparPastasVaziasOrigem(origAbs);

        var ok = erros.Count == 0;
        var msg = ok
            ? $"Migração concluída: {movidos} arquivo(s) movido(s) para {destAbs}."
            : $"Migração parcial ({movidos} movido(s), {erros.Count} erro(s)).";

        return avaliacao with
        {
            Success = ok,
            MovedFilesCount = movidos,
            Message = msg,
            Errors = erros
        };
    }

    public async Task<ResultadoMigracaoBiblioteca> MigrarTempDownloadsLegadoAsync(
        string libraryDir,
        string? tempDownloadsDir = null,
        CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(libraryDir))
        {
            return new ResultadoMigracaoBiblioteca(false, false, "", "", 0, 0, 0, "", "Diretório da Biblioteca inválido.");
        }

        var tempEfetiva = tempDownloadsDir ?? _tempDownloadsDir;
        var legado = CaminhosPipeline.ObterPastaTempDownloadsLegada(libraryDir);
        var destino = CaminhosPipeline.ObterPastaTempDownloads(libraryDir, tempDownloadsDir: tempEfetiva);
        if (string.Equals(Path.GetFullPath(legado), Path.GetFullPath(destino), StringComparison.OrdinalIgnoreCase)
            || !_fs.DiretorioExiste(legado))
        {
            return new ResultadoMigracaoBiblioteca(true, true, legado, destino, 0, 0, _fs.ObterEspacoLivreBytes(destino), destino,
                "Nenhuma pasta temporária legada encontrada para migrar.");
        }

        var erros = new List<string>();
        await MoverTorrentsParaPastaAsync(legado, destino, ct).ConfigureAwait(false);
        var movidos = MoverArvoreArquivos(legado, destino, erros);
        AtualizarCaminhosEpisodios(libraryDir, libraryDir, legado, destino);
        LimparPastasVaziasOrigem(legado);
        if (_fs.DiretorioExiste(legado) && _fs.DiretorioEstaVazio(legado))
        {
            _fs.RemoverDiretorio(legado);
        }

        var ok = erros.Count == 0;
        return new ResultadoMigracaoBiblioteca(
            ok, true, legado, destino, movidos, 0, _fs.ObterEspacoLivreBytes(destino), destino,
            ok ? $"Pasta temporária legada migrada ({movidos} arquivo(s))." : $"Migração legada parcial ({erros.Count} erro(s)).",
            erros);
    }

    private async Task MoverTorrentsParaPastaAsync(string origemTemp, string destinoTemp, CancellationToken ct)
    {
        if (_downloader is null || !await _downloader.EstaOnlineAsync(ct).ConfigureAwait(false))
        {
            return;
        }
        var hashes = _repo.ListarEpisodios()
            .Where(e => !string.IsNullOrWhiteSpace(e.TorrentHash))
            .Select(e => e.TorrentHash!.Trim())
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToArray();
        if (hashes.Length == 0) { return; }

        var estados = await _downloader.ObterStatusTorrentsEmLoteAsync(hashes, ct).ConfigureAwait(false);
        foreach (var (hash, st) in estados)
        {
            if (string.IsNullOrWhiteSpace(st.SavePath) || !CaminhosPipeline.EstaDentroDe(st.SavePath, origemTemp))
            {
                continue;
            }
            var rel = Path.GetRelativePath(Path.GetFullPath(origemTemp), Path.GetFullPath(st.SavePath));
            var novoSave = rel == "." ? destinoTemp : Path.Combine(destinoTemp, rel);
            _fs.GarantirDiretorio(novoSave);
            await _downloader.MoverTorrentAsync(hash, novoSave, ct).ConfigureAwait(false);
        }
    }

    private int MoverArvoreArquivos(string origAbs, string destAbs, List<string> erros, string? pastaIgnorar = null)
    {
        var movidos = 0;
        _fs.GarantirDiretorio(destAbs);
        foreach (var arq in _fs.ListarArquivosRecursivo(origAbs))
        {
            if (!string.IsNullOrEmpty(pastaIgnorar) && CaminhosPipeline.EstaDentroDe(arq, pastaIgnorar))
            {
                continue;
            }
            var rel = Path.GetRelativePath(origAbs, arq);
            var destArq = Path.Combine(destAbs, rel);
            var destPai = Path.GetDirectoryName(destArq);
            if (!string.IsNullOrWhiteSpace(destPai))
            {
                _fs.GarantirDiretorio(destPai);
            }
            try
            {
                _fs.MoverArquivo(arq, destArq, overwrite: true);
                movidos++;
            }
            catch (Exception ex)
            {
                erros.Add($"{rel}: {ex.Message}");
            }
        }
        return movidos;
    }

    private void AtualizarCaminhosEpisodios(string origLib, string destLib, string origTemp, string destTemp)
    {
        foreach (var ep in _repo.ListarEpisodios())
        {
            var novoProc = RemapearCaminho(ep.ProcessedFilePath, origLib, destLib);
            var novoRaw = RemapearCaminho(ep.RawFilePath, origTemp, destTemp);
            if (novoProc != ep.ProcessedFilePath || novoRaw != ep.RawFilePath)
            {
                _repo.SalvarEpisodio(ep with { ProcessedFilePath = novoProc, RawFilePath = novoRaw });
            }
        }
    }

    private static string? RemapearCaminho(string? atual, string origBase, string destBase)
    {
        if (string.IsNullOrWhiteSpace(atual) || string.Equals(origBase, destBase, StringComparison.OrdinalIgnoreCase))
        {
            return atual;
        }
        var abs = Path.GetFullPath(atual);
        if (!CaminhosPipeline.EstaDentroDe(abs, origBase))
        {
            return atual;
        }
        var rel = Path.GetRelativePath(Path.GetFullPath(origBase), abs);
        return Path.Combine(Path.GetFullPath(destBase), rel);
    }

    private void LimparPastasVaziasOrigem(string origAbs)
    {
        var subdirs = _fs.ListarSubdiretoriosRecursivo(origAbs).OrderByDescending(p => p.Length);
        foreach (var dir in subdirs)
        {
            if (_fs.DiretorioExiste(dir) && _fs.DiretorioEstaVazio(dir))
            {
                _fs.RemoverDiretorio(dir);
            }
        }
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
}
