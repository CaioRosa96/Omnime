using Ace.Adapters.System;

namespace Ace.Adapters.Tests;

public sealed class WindowsNtfsFileSystemTests : IDisposable
{
    private readonly string _tempDir;

    public WindowsNtfsFileSystemTests()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), $"ace_ntfs_test_{Guid.NewGuid():N}");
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
    public void CriarHardlinkOuCopiar_CriaHardlinkNtfsComMesmoInodeESha256()
    {
        var fs = new WindowsNtfsFileSystemAdapter();
        var origem = Path.Combine(_tempDir, "temp", "ep01.mkv");
        var destino = Path.Combine(_tempDir, "lib", "Anime", "ep01.mkv");

        fs.GarantirDiretorio(Path.GetDirectoryName(origem)!);
        File.WriteAllBytes(origem, "video-payload-123456"u8.ToArray());

        Assert.True(fs.CriarHardlinkOuCopiar(origem, destino));
        Assert.True(fs.ArquivoExiste(destino));
        Assert.Equal(fs.ObterTamanhoArquivo(origem), fs.ObterTamanhoArquivo(destino));

        var hashOrig = fs.CalcularSha256Arquivo(origem);
        var hashDest = fs.CalcularSha256Arquivo(destino);
        Assert.NotNull(hashOrig);
        Assert.Equal(hashOrig, hashDest);

        if (OperatingSystem.IsWindows())
        {
            Assert.True(fs.ArquivosCompartilhamInode(origem, destino));
            Assert.Equal(fs.ObterChaveInode(origem), fs.ObterChaveInode(destino));

            // Substituição atômica quando destino já existe como cópia separada
            var copia = Path.Combine(_tempDir, "lib", "Anime", "ep01_copia.mkv");
            File.Copy(origem, copia);
            Assert.False(fs.ArquivosCompartilhamInode(origem, copia));
            Assert.True(fs.CriarHardlinkOuCopiar(origem, copia));
            Assert.True(fs.ArquivosCompartilhamInode(origem, copia));
        }
    }
}
