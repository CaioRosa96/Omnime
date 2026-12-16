namespace Ace.Ports;

/// <summary>Contrato para adaptadores de tradução de texto de sinopses.</summary>
public interface ISynopsisTranslatorPort
{
    Task<string?> TraduzirTextoAsync(
        string texto,
        string idiomaDestino = "pt",
        CancellationToken ct = default);

    bool EstaDisponivel();

    void Fechar();
}
