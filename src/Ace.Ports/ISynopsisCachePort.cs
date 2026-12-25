namespace Ace.Ports;

/// <summary>Contrato para persistência e consulta de traduções de sinopses.</summary>
public interface ISynopsisCachePort
{
    void DefinirCapasDir(string capasDir);

    string? Obter(int anilistId, string textoOriginal);

    void Salvar(int anilistId, string textoOriginal, string textoPt);

    int LimparDisco();
}
