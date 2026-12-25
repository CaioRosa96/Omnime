using Ace.Ports;

namespace Ace.Presentation;

/// <summary>Regras puras e Zero-GUI de detecção e apresentação do easter egg Doom nas barras de pesquisa.</summary>
public static class EasterEggSearchDetector
{
    public const string TermoGatilhoDoom = "doom";
    public const int AtrasoConfirmacaoDebounceMs = 650;

    /// <summary>
    /// Identifica correspondência exata do termo "doom" ignorando maiúsculas/minúsculas e espaços nas pontas,
    /// bloqueando falsos positivos parciais como "Kingdom" ou "Doomsday".
    /// </summary>
    public static bool EhGatilhoDoom(string? texto)
    {
        if (string.IsNullOrWhiteSpace(texto))
        {
            return false;
        }
        return texto.AsSpan().Trim().Equals(TermoGatilhoDoom.AsSpan(), StringComparison.OrdinalIgnoreCase);
    }

    public static string DescreverEstado(StatusDoomSidecar status, bool modoMock)
    {
        ArgumentNullException.ThrowIfNull(status);
        if (modoMock)
        {
            return "Modo Mock ativo: pronto para simular o lançamento do Chocolate Doom 3.1.1 com Freedoom: Phase 1 sem downloads.";
        }
        if (status.ProntoParaJogar)
        {
            return "Chocolate Doom 3.1.1 e Freedoom: Phase 1 (freedoom1.wad) prontos no cache local (100% offline).";
        }
        if (status.EngineInstalada && !status.WadInstalado)
        {
            return "Motor Chocolate Doom encontrado, mas falta o IWAD livre Freedoom: Phase 1 (~23 MB).";
        }
        if (!status.EngineInstalada && status.WadInstalado)
        {
            return "Freedoom: Phase 1 encontrado, mas falta o motor Chocolate Doom 3.1.1 (~9,3 MB).";
        }
        return "Download sob demanda (~32,4 MB via GitHub oficial com verificação SHA-256). Após baixar, funciona 100% offline.";
    }

    public static string TextoBotaoPrincipal(StatusDoomSidecar status, bool modoMock, bool ocupado)
    {
        ArgumentNullException.ThrowIfNull(status);
        if (ocupado)
        {
            return "Aguarde...";
        }
        if (modoMock)
        {
            return "Simular Partida (Mock)";
        }
        return status.ProntoParaJogar ? "Jogar Freedoom" : "Baixar e Jogar (~32 MB)";
    }
}
