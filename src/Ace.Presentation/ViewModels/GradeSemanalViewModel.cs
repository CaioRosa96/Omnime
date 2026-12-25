using Ace.Domain;

namespace Ace.Presentation.ViewModels;

/// <summary>Sub-ViewModel responsável por temporada/ano, filtros, paginação e sinopses da Grade Semanal.</summary>
public sealed class GradeSemanalViewModel : ViewModelBase
{
    private IReadOnlyList<AnimeSeasonCardDto> _bruta = [];
    private IReadOnlyList<AnimeSeasonCardDto> _filtrada = [];
    private int _diaSelecionado = SeasonGridState.DiaTodosIndex;
    private string _textoBusca = string.Empty;
    private bool _ocultarNaWatchlist;
    private string _ordenacao = "popularidade";
    private string _estacaoSelecionada;
    private int _anoSelecionado;
    private int _limiteVisivel = SeasonGridState.TamanhoPaginaPadrao;
    private int _totalFiltrados;
    private string _contagemTexto = "Nenhum anime carregado";
    private bool _devMode;

    public GradeSemanalViewModel()
    {
        (_estacaoSelecionada, _anoSelecionado) = Formatadores.ObterEstacaoEAnoAtuais(uppercase: true);
    }

    public int DiaSelecionado
    {
        get => _diaSelecionado;
        set { if (SetField(ref _diaSelecionado, value)) { ResetarPaginacaoERecomputar(); } }
    }

    public string TextoBusca
    {
        get => _textoBusca;
        set { if (SetField(ref _textoBusca, value)) { ResetarPaginacaoERecomputar(); } }
    }

    public bool OcultarNaWatchlist
    {
        get => _ocultarNaWatchlist;
        set { if (SetField(ref _ocultarNaWatchlist, value)) { ResetarPaginacaoERecomputar(); } }
    }

    public string Ordenacao
    {
        get => _ordenacao;
        set { if (SetField(ref _ordenacao, value)) { ResetarPaginacaoERecomputar(); } }
    }

    public string EstacaoSelecionada
    {
        get => _estacaoSelecionada;
        set => SetField(ref _estacaoSelecionada, ProfileOptions.NormalizarEstacao(value));
    }

    public int AnoSelecionado
    {
        get => _anoSelecionado;
        set => SetField(ref _anoSelecionado, Math.Max(ProfileOptions.AnoMinimoTemporada, value));
    }

    public int TotalBruto => _bruta.Count;
    public int TotalFiltrados { get => _totalFiltrados; private set => SetField(ref _totalFiltrados, value); }
    public IReadOnlyList<AnimeSeasonCardDto> Filtrada { get => _filtrada; private set => SetField(ref _filtrada, value); }
    public string ContagemTexto { get => _contagemTexto; private set => SetField(ref _contagemTexto, value); }
    public bool TemMaisParaCarregar => _filtrada.Count < _totalFiltrados;
    public string BotaoCarregarMaisTexto => TemMaisParaCarregar
        ? $"Carregar mais ({_totalFiltrados - _filtrada.Count} restantes)"
        : string.Empty;

    public IReadOnlyList<AnimeSeasonCardDto> ObterBruta() => _bruta;

    public AnimeSeasonCardDto? ObterCardPorId(int anilistId)
        => _bruta.FirstOrDefault(a => a.AnilistId == anilistId);

    public void DefinirDadosBrutos(IReadOnlyList<AnimeSeasonCardDto> animes, bool selecionarDiaInicial = false)
    {
        var total = animes.Count;
        var temPopExplicita = animes.Any(a => a.Popularity > 0);
        _bruta = animes.Select((a, idx) => a with
        {
            ShowDevMetadata = _devMode,
            Popularity = temPopExplicita ? a.Popularity : Math.Max(1, total - idx),
        }).ToArray();
        if (selecionarDiaInicial)
        {
            var weekdayHoje = ((int)DateTime.Now.DayOfWeek + 6) % 7;
            _diaSelecionado = SeasonGridState.EscolherDiaInicial(_bruta, weekdayHoje, _estacaoSelecionada, _anoSelecionado);
            RaisePropertyChanged(nameof(DiaSelecionado));
        }
        ResetarPaginacaoERecomputar();
    }

    public void DefinirDevMode(bool devMode)
    {
        if (_devMode == devMode) { return; }
        _devMode = devMode;
        _bruta = _bruta.Select(a => a with { ShowDevMetadata = devMode }).ToArray();
        Recomputar();
    }

    public void CarregarMais()
    {
        _limiteVisivel += SeasonGridState.TamanhoPaginaPadrao;
        Recomputar();
    }

    public void MarcarTracked(int anilistId, bool tracked)
        => AtualizarCard(anilistId, a => a with { IsTracked = tracked });

    public void AlternarExpansaoSinopse(int anilistId)
        => AtualizarCard(anilistId, a => a with { SynopsisExpanded = !a.SynopsisExpanded });

    public void AplicarTraducaoSinopse(int anilistId, string traducao)
        => AtualizarCard(anilistId, a => a with { TranslatedSynopsis = traducao });

    public void AtualizarCapaLocal(int anilistId, string caminhoCapa)
        => AtualizarCard(anilistId, a => a with { CoverLocalPath = caminhoCapa });

    private void AtualizarCard(int anilistId, Func<AnimeSeasonCardDto, AnimeSeasonCardDto> transformar)
    {
        var alterou = false;
        var nova = _bruta.Select(a =>
        {
            if (a.AnilistId != anilistId) { return a; }
            alterou = true;
            return transformar(a);
        }).ToArray();

        if (alterou)
        {
            _bruta = nova;
            Recomputar();
        }
    }

    private void ResetarPaginacaoERecomputar()
    {
        _limiteVisivel = SeasonGridState.TamanhoPaginaPadrao;
        Recomputar();
    }

    private void Recomputar()
    {
        var todos = SeasonGridState.FiltrarEOrdenar(
            _bruta,
            _diaSelecionado,
            _textoBusca,
            _ocultarNaWatchlist,
            _ordenacao);
        TotalFiltrados = todos.Count;
        Filtrada = SeasonGridState.Paginar(todos, _limiteVisivel);
        ContagemTexto = SeasonGridState.FormatarContagem(todos.Count, _bruta.Count);
        RaisePropertyChanged(nameof(TemMaisParaCarregar));
        RaisePropertyChanged(nameof(BotaoCarregarMaisTexto));
    }
}
