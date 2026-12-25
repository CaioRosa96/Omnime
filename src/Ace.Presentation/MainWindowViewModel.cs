using Ace.Domain;
using Ace.Ports;
using Ace.Presentation.ViewModels;

namespace Ace.Presentation;

/// <summary>ViewModel coordenador principal Zero-GUI compondo Grade, Watchlist e Rodapé.</summary>
public sealed partial class MainWindowViewModel : ViewModelBase
{
    private readonly IAppControllerPort _controller;
    private readonly IInterfaceGraficaPort _gui;
    private string _abaAtiva = "grade";
    private string _temaAtual;
    private ThemePalette _paletaAtual;
    private SystemStatusDto _statusSistema;
    private SidebarCountersDto _contadores = new(0, 0, 0, 0);
    private ResultadoVerificacaoAtualizacao? _atualizacaoDisponivel;
    private long _syncSeq;

    public MainWindowViewModel(IAppControllerPort controller, IInterfaceGraficaPort gui, bool modoMock = false)
    {
        _controller = controller ?? throw new ArgumentNullException(nameof(controller));
        _gui = gui ?? throw new ArgumentNullException(nameof(gui));
        ModoMock = modoMock;

        _temaAtual = ThemeTokens.ResolverChaveTema(controller.ObterTemaAtual());
        _paletaAtual = ThemeTokens.ObterPaleta(_temaAtual);
        _statusSistema = controller.ObterStatusSistema();
        Rodape.DefinirDevMode(DevMode);
        Grade.DefinirDevMode(DevMode);
        Watchlist.DefinirDevMode(DevMode);
        Rodape.DefinirLogs(controller.ObterLogsRecentes());

        Grade.PropertyChanged += (_, _) => RepassarSubViewModel(nameof(GradeFiltrada), nameof(ContagemGradeTexto), nameof(DiaSelecionado));
        Watchlist.PropertyChanged += (_, _) => RepassarSubViewModel(nameof(WatchlistFiltrada), nameof(EstadoVazioWatchlist));
        Rodape.PropertyChanged += (_, _) => RepassarSubViewModel(nameof(Logs), nameof(MensagemStatus), nameof(Ocupado));

        _controller.LogEmitido += linha => _gui.Dispatch(() => Rodape.RegistrarLinha(linha));
        _controller.CicloConcluido += resumo => _gui.Dispatch(() => Rodape.RegistrarCicloConcluido(resumo.Buscados, resumo.Processados));
        _controller.EstadoAtualizado += () => _gui.Dispatch(RecarregarSnapshot);
    }

    public GradeSemanalViewModel Grade { get; } = new();
    public WatchlistViewModel Watchlist { get; } = new();
    public RodapeConsoleViewModel Rodape { get; } = new();
    public IAppControllerPort Controller => _controller;
    public IInterfaceGraficaPort Gui => _gui;
    public bool DevMode => _controller.ObterConfiguracaoAtual().DevMode;
    public bool ModoMock { get; }
    public string TituloJanela => ModoMock ? "ACE — Acervo Central de Entretenimento [MODO MOCK]" : "ACE — Acervo Central de Entretenimento";

    public string AbaAtiva
    {
        get => _abaAtiva;
        set
        {
            if (SetField(ref _abaAtiva, value))
            {
                Watchlist.ModoAtivo = value is WatchlistState.ModoEmAndamento or WatchlistState.ModoDownloads ? value : WatchlistState.ModoTodos;
            }
        }
    }

    public int DiaSelecionado { get => Grade.DiaSelecionado; set => Grade.DiaSelecionado = value; }
    public string TextoBuscaGrade { get => Grade.TextoBusca; set => Grade.TextoBusca = value; }
    public bool OcultarNaWatchlist { get => Grade.OcultarNaWatchlist; set => Grade.OcultarNaWatchlist = value; }
    public string OrdenacaoGrade { get => Grade.Ordenacao; set => Grade.Ordenacao = value; }
    public string TextoBuscaWatchlist { get => Watchlist.TextoBusca; set => Watchlist.TextoBusca = value; }
    public bool ExibirAssistidos { get => Watchlist.ExibirAssistidos; set => Watchlist.ExibirAssistidos = value; }

    public string TemaAtual { get => _temaAtual; private set => SetField(ref _temaAtual, value); }
    public ThemePalette PaletaAtual { get => _paletaAtual; private set => SetField(ref _paletaAtual, value); }
    public SystemStatusDto StatusSistema { get => _statusSistema; private set => SetField(ref _statusSistema, value); }
    public SidebarCountersDto Contadores { get => _contadores; private set => SetField(ref _contadores, value); }
    public ResultadoVerificacaoAtualizacao? AtualizacaoDisponivel { get => _atualizacaoDisponivel; private set => SetField(ref _atualizacaoDisponivel, value); }

    public IReadOnlyList<AnimeSeasonCardDto> GradeFiltrada => Grade.Filtrada;
    public string ContagemGradeTexto => Grade.ContagemTexto;
    public IReadOnlyList<TrackedAnimeDto> WatchlistFiltrada => Watchlist.Filtrada;
    public EstadoVazioWatchlistVm EstadoVazioWatchlist => Watchlist.EstadoVazio;
    public IReadOnlyList<string> Logs => Rodape.Logs;
    public bool Ocupado => Rodape.Ocupado;
    public string MensagemStatus => Rodape.MensagemStatus;

    public async Task InicializarAsync(CancellationToken ct = default)
    {
        _gui.Dispatch(() => Rodape.Ocupado = true);
        try
        {
            _controller.Iniciar();
            var cache = await _controller.CarregarTemporadaCacheAsync(ct).ConfigureAwait(false);
            _gui.Dispatch(() =>
            {
                Grade.DefinirDadosBrutos(cache, selecionarDiaInicial: true);
                RecarregarSnapshot();
            });
            if (cache.Count == 0 && !ModoMock) { await SincronizarTemporadaAsync(ct).ConfigureAwait(false); }
            else if (_controller.ObterConfiguracaoAtual().AutoTranslateSynopses && cache.Count > 0) { _ = TraduzirSinopsesVisiveisEmSegundoPlanoAsync(ct); }
            if (!ModoMock && _controller.ObterConfiguracaoAtual().VerificarAtualizacoesAuto) { _ = VerificarAtualizacaoSilenciosaAsync(ct); }
        }
        finally { _gui.Dispatch(() => Rodape.Ocupado = false); }
    }

    public void RecarregarSnapshot()
    {
        var dev = DevMode;
        var wl = _controller.ListarWatchlistSnapshot();
        Rodape.DefinirDevMode(dev);
        Grade.DefinirDevMode(dev);
        Watchlist.DefinirDevMode(dev);
        if (!dev && AbaAtiva == "sistema") { AbaAtiva = "grade"; }
        Watchlist.DefinirDadosBrutos(wl);
        StatusSistema = _controller.ObterStatusSistema();
        Rodape.DefinirLogs(_controller.ObterLogsRecentes());
        Contadores = PresentationMappers.CalcularContadoresSidebar(Grade.TotalBruto, wl);
        RaisePropertyChanged(nameof(DevMode));
        RaisePropertyChanged(nameof(InicializacaoInicialConcluida));
    }

    public bool InicializacaoInicialConcluida => _controller.InicializacaoInicialConcluida;

    private void RepassarSubViewModel(params string[] nomes) { foreach (var n in nomes) { RaisePropertyChanged(n); } }
}
