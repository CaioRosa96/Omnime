using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Xunit;

namespace Ace.Presentation.Tests;

public sealed class QBittorrentPresenterTests
{
    [Fact]
    public void ObterResumoModo_DeveDescreverDuasInstanciasEInstanciaUnicaExplicitamente()
    {
        var duas = QBittorrentPresenter.ObterResumoModo(ModoQBittorrent.Gerenciado, "http://127.0.0.1:18080");
        Assert.True(duas.EhDuasInstancias);
        Assert.Contains("2 instâncias", duas.TituloCurto, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("18080", duas.DescricaoCurta, StringComparison.Ordinal);
        Assert.Contains("pessoal", duas.DescricaoCurta, StringComparison.OrdinalIgnoreCase);

        var unicaFallback = QBittorrentPresenter.ObterResumoModo(ModoQBittorrent.Avancado, "");
        Assert.False(unicaFallback.EhDuasInstancias);
        Assert.Contains("1 instância única", unicaFallback.TituloCurto, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("http://127.0.0.1:8080", unicaFallback.DescricaoCurta, StringComparison.Ordinal);

        var unicaCustom = QBittorrentPresenter.ObterResumoModo(ModoQBittorrent.Avancado, "http://127.0.0.1:9090");
        Assert.False(unicaCustom.EhDuasInstancias);
        Assert.Contains("9090", unicaCustom.DescricaoCurta, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData(true, ModoQBittorrent.Gerenciado, "Conectado", "Instância ACE (18080")]
    [InlineData(false, ModoQBittorrent.Gerenciado, "Offline", "Zero-Config")]
    [InlineData(true, ModoQBittorrent.Avancado, "Conectado", "Instância única ativa")]
    [InlineData(false, ModoQBittorrent.Avancado, "Offline", "Instância única offline")]
    public void ApresentarStatusSidebar_DeveDiferenciarModosOnlineEOffline(
        bool online,
        ModoQBittorrent modo,
        string tituloEsperado,
        string trechoDetalhe)
    {
        var cfg = new ConfiguracaoSistema
        {
            QbModo = modo,
            QbUrl = modo == ModoQBittorrent.Gerenciado ? "http://127.0.0.1:18080" : "http://127.0.0.1:8080",
        };
        var status = new SystemStatusDto(online, true, true, true, true, 0, 0);

        var vm = QBittorrentPresenter.ApresentarStatusSidebar(status, cfg);

        Assert.Equal(tituloEsperado, vm.TituloCurto);
        Assert.Contains(trechoDetalhe, vm.DetalheAmigavel, StringComparison.Ordinal);
    }

    [Fact]
    public void ApresentarDiagnostico_DeveOrientarAmbosOsModosEmAuthEOffline()
    {
        var auth = QBittorrentPresenter.ApresentarDiagnostico(
            new DiagnosticoConexaoDownloader(false, StatusConexaoDownloader.AuthInvalida, "403"));
        Assert.Contains("2 instâncias", auth.DetalheAmigavel, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("1 instância única", auth.DetalheAmigavel, StringComparison.OrdinalIgnoreCase);

        var offline = QBittorrentPresenter.ApresentarDiagnostico(
            new DiagnosticoConexaoDownloader(false, StatusConexaoDownloader.OfflineRecusado, "recusado"));
        Assert.Contains("2 instâncias", offline.DetalheAmigavel, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("1 instância única", offline.DetalheAmigavel, StringComparison.OrdinalIgnoreCase);
    }
}
