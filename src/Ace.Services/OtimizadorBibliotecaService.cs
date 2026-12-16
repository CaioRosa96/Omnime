using Ace.Domain;
using Ace.Ports;

namespace Ace.Services;

/// <summary>Converte cópias duplicadas ORIGINAL_PT na Biblioteca em hardlinks NTFS sem tocar em seeds.</summary>
public sealed class OtimizadorBibliotecaService
{
    private readonly IRepositoryPort _repo;
    private readonly IFileSystemPort _fs;
    private string _libraryDir;
    private string? _tempDownloadsDir;

    public OtimizadorBibliotecaService(
        IRepositoryPort repo,
        IFileSystemPort fileSystem,
        string libraryDir,
        string? tempDownloadsDir = null)
    {
        _repo = repo;
        _fs = fileSystem;
        _libraryDir = libraryDir;
        _tempDownloadsDir = tempDownloadsDir;
    }

    public void DefinirLibraryDir(string novoDir) => _libraryDir = novoDir;

    public void DefinirTempDownloadsDir(string? novoDir) => _tempDownloadsDir = novoDir;

    public ResultadoOtimizacaoBiblioteca DeduplicarHardlinks()
    {
        var verificados = 0;
        var criados = 0;
        long economizados = 0;
        var jaHardlinks = 0;
        var distintos = 0;
        var erros = new List<string>();

        foreach (var ep in _repo.ListarEpisodios())
        {
            var raw = ep.RawFilePath;
            var proc = ep.ProcessedFilePath;
            if (string.IsNullOrWhiteSpace(raw) || string.IsNullOrWhiteSpace(proc))
            {
                continue;
            }
            if (!_fs.ArquivoExiste(raw) || !_fs.ArquivoExiste(proc))
            {
                continue;
            }
            if (!CaminhosPipeline.PodeModificarArquivoBiblioteca(proc, raw, _libraryDir, _tempDownloadsDir).PodeModificar)
            {
                continue;
            }

            verificados++;
            var (tamBytes, status) = SubstituirPorHardlinkSeIdentico(raw, proc);
            switch (status)
            {
                case "hardlink_criado":
                    criados++;
                    economizados += tamBytes;
                    break;
                case "ja_hardlink":
                    jaHardlinks++;
                    break;
                case "diferente":
                    distintos++;
                    break;
                default:
                    erros.Add($"{ep.EpisodeId}: não foi possível substituir por hardlink ({proc}).");
                    break;
            }
        }

        var msg = criados > 0
            ? $"Otimização concluída: {criados} arquivo(s) compartilhado(s) sem duplicar ({Formatadores.FormatarTamanhoBytes(economizados)} liberados em disco)."
            : $"Biblioteca verificada ({verificados} arquivo(s)): {jaHardlinks} já compartilhado(s), {distintos} distinto(s).";

        return new ResultadoOtimizacaoBiblioteca(
            ArquivosVerificados: verificados,
            HardlinksCriados: criados,
            BytesEconomizados: economizados,
            JaHardlinks: jaHardlinks,
            IgnoradosDiferentes: distintos,
            Erros: erros,
            Mensagem: msg);
    }

    private (long BytesEconomizados, string Status) SubstituirPorHardlinkSeIdentico(string origemRaw, string destinoBib)
    {
        if (string.Equals(Path.GetFullPath(origemRaw), Path.GetFullPath(destinoBib), StringComparison.OrdinalIgnoreCase))
        {
            return (0, "diferente");
        }
        if (_fs.ArquivosCompartilhamInode(origemRaw, destinoBib))
        {
            return (0, "ja_hardlink");
        }

        var tamOrig = _fs.ObterTamanhoArquivo(origemRaw);
        var tamDest = _fs.ObterTamanhoArquivo(destinoBib);
        if (tamOrig <= 0 || tamOrig != tamDest)
        {
            return (0, "diferente");
        }

        var hashOrig = _fs.CalcularSha256Arquivo(origemRaw);
        var hashDest = _fs.CalcularSha256Arquivo(destinoBib);
        if (string.IsNullOrEmpty(hashOrig) || !string.Equals(hashOrig, hashDest, StringComparison.Ordinal))
        {
            return (0, "diferente");
        }

        if (_fs.CriarHardlinkOuCopiar(origemRaw, destinoBib)
            && _fs.ArquivosCompartilhamInode(origemRaw, destinoBib))
        {
            return (tamOrig, "hardlink_criado");
        }
        return (0, "falha_hardlink");
    }
}
