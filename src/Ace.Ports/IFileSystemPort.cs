namespace Ace.Ports;

/// <summary>Contrato abstrato para operações de sistema de arquivos, hardlinks NTFS e medição de disco.</summary>
public interface IFileSystemPort
{
    bool ArquivoExiste(string caminho);

    bool DiretorioExiste(string caminho);

    void GarantirDiretorio(string caminho);

    long ObterTamanhoArquivo(string caminho);

    long ObterEspacoLivreBytes(string caminho);

    bool CriarHardlinkOuCopiar(string origem, string destino);

    void MoverArquivo(string origem, string destino, bool overwrite = true);

    void RemoverArquivo(string caminho);

    bool DiretorioEstaVazio(string caminho);

    void RemoverDiretorio(string caminho);

    string? ObterChaveInode(string caminho);

    bool ArquivosCompartilhamInode(string caminhoA, string caminhoB);

    string? CalcularSha256Arquivo(string caminho);

    IReadOnlyList<string> ListarArquivosRecursivo(string raiz);

    IReadOnlyList<string> ListarSubdiretoriosRecursivo(string raiz);
}
