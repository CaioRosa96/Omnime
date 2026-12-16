namespace Ace.Presentation.ViewModels;

/// <summary>Sub-ViewModel responsável pela projeção, ordenação, filtragem e resumo da Watchlist.</summary>
public sealed class WatchlistViewModel : ViewModelBase
{
    private IReadOnlyList<TrackedAnimeDto> _bruta = [];
    private IReadOnlyList<TrackedAnimeDto> _filtrada = [];
    private string _modoAtivo = WatchlistState.ModoTodos;
    private string _textoBusca = string.Empty;
    private bool _exibirAssistidos;
    private string _ordenacao = "padrao";
    private bool _devMode;
    private WatchlistStorageSummaryDto _resumoGlobal = WatchlistSummaryCalculator.CalcularResumoGlobal([]);
    private EstadoVazioWatchlistVm _estadoVazio = WatchlistState.ObterEstadoVazio(WatchlistState.ModoTodos);

    public string ModoAtivo
    {
        get => _modoAtivo;
        set { if (SetField(ref _modoAtivo, value)) { Recomputar(); } }
    }

    public string TextoBusca
    {
        get => _textoBusca;
        set { if (SetField(ref _textoBusca, value)) { Recomputar(); } }
    }

    public bool ExibirAssistidos
    {
        get => _exibirAssistidos;
        set { if (SetField(ref _exibirAssistidos, value)) { Recomputar(); } }
    }

    public string Ordenacao
    {
        get => _ordenacao;
        set { if (SetField(ref _ordenacao, value)) { Recomputar(); } }
    }

    public IReadOnlyList<TrackedAnimeDto> Bruta => _bruta;
    public IReadOnlyList<TrackedAnimeDto> Filtrada { get => _filtrada; private set => SetField(ref _filtrada, value); }
    public WatchlistStorageSummaryDto ResumoGlobal { get => _resumoGlobal; private set => SetField(ref _resumoGlobal, value); }
    public EstadoVazioWatchlistVm EstadoVazio { get => _estadoVazio; private set => SetField(ref _estadoVazio, value); }

    public void DefinirDadosBrutos(IReadOnlyList<TrackedAnimeDto> animes)
    {
        _bruta = AplicarFlagDev(animes, _devMode);
        Recomputar();
    }

    public void DefinirDevMode(bool devMode)
    {
        if (_devMode == devMode) { return; }
        _devMode = devMode;
        _bruta = AplicarFlagDev(_bruta, devMode);
        Recomputar();
    }

    private static IReadOnlyList<TrackedAnimeDto> AplicarFlagDev(IReadOnlyList<TrackedAnimeDto> lista, bool devMode) =>
        lista.Select(a => a with
        {
            ShowDevMetadata = devMode,
            Episodes = a.Episodes.Select(e => e with { ShowDevMetadata = devMode }).ToArray(),
        }).ToArray();

    private void Recomputar()
    {
        var filtrados = WatchlistState.FiltrarAnimesPorModo(_bruta, _modoAtivo, _textoBusca);
        Filtrada = WatchlistSummaryCalculator.OrdenarAnimes(filtrados, _ordenacao);
        ResumoGlobal = WatchlistSummaryCalculator.CalcularResumoGlobal(_bruta);
        EstadoVazio = WatchlistState.ObterEstadoVazio(_modoAtivo, !string.IsNullOrWhiteSpace(_textoBusca), _bruta.Count);
    }
}
