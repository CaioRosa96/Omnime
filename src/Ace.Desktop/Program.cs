using System.Runtime.InteropServices;
using Ace.Adapters.Integrations;
using Ace.Adapters.Persistence;
using Ace.Adapters.System;
using Ace.Domain;
using Ace.Ports;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Avalonia;

namespace Ace.Desktop;

/// <summary>Ponto de entrada do ACE (.NET 10 + Avalonia) com suporte a --check, --mock-check e --mock.</summary>
public static class Program
{
    public static bool ModoMockAtivo { get; private set; }
    public static string? TemaInicialOverride { get; private set; }

    private const int AttachParentProcess = -1;

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool AttachConsole(int dwProcessId);

    [STAThread]
    public static int Main(string[] args)
    {
        var ehCheck = args.Any(a => string.Equals(a, "--check", StringComparison.OrdinalIgnoreCase));
        var ehMockCheck = args.Any(a => string.Equals(a, "--mock-check", StringComparison.OrdinalIgnoreCase));

        if (ehCheck || ehMockCheck)
        {
            TentarAnexarConsolePai();
            return ehCheck
                ? ExecutarDiagnosticoAsync().GetAwaiter().GetResult()
                : ExecutarMockCheckAsync().GetAwaiter().GetResult();
        }

        ModoMockAtivo = args.Any(a => string.Equals(a, "--mock", StringComparison.OrdinalIgnoreCase));
        TemaInicialOverride = ExtrairValorArgumento(args, "--tema");
        if (!string.IsNullOrWhiteSpace(TemaInicialOverride) && !ModoMockAtivo)
        {
            new EnvJsonConfigStore().SalvarTema(ThemeTokens.ResolverChaveTema(TemaInicialOverride));
        }
        BuildAvaloniaApp().StartWithClassicDesktopLifetime(args);
        return 0;
    }

    private static string? ExtrairValorArgumento(string[] args, string flag)
    {
        for (var i = 0; i < args.Length; i++)
        {
            if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
            {
                return args[i + 1].Trim();
            }
            if (args[i].StartsWith($"{flag}=", StringComparison.OrdinalIgnoreCase))
            {
                return args[i][(flag.Length + 1)..].Trim();
            }
        }
        return null;
    }

    private static void TentarAnexarConsolePai()
    {
        if (OperatingSystem.IsWindows() && !Console.IsOutputRedirected)
        {
            AttachConsole(AttachParentProcess);
        }
    }

    public static AppBuilder BuildAvaloniaApp()
        => AppBuilder.Configure<App>()
            .UsePlatformDetect()
            .LogToTrace();

    private static async Task<int> ExecutarMockCheckAsync()
    {
        var controller = new MockAppController();
        var gui = new HeadlessGuiPort();
        var vm = new MainWindowViewModel(controller, gui, modoMock: true);

        await vm.InicializarAsync().ConfigureAwait(false);
        vm.DiaSelecionado = SeasonGridState.DiaTodosIndex;

        foreach (var (chave, _) in ThemeTokens.ObterOpcoesTemas())
        {
            vm.AlterarTema(chave);
        }

        await vm.ExpandirOuTraduzirSinopseAsync(21519).ConfigureAwait(false);
        var sinopseTraduzida = vm.Grade.ObterCardPorId(21519)?.TranslatedSynopsis;
        var buscaGlobal = await vm.BuscarAnimesGlobalAsync("Steins").ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(sinopseTraduzida) || buscaGlobal.Count == 0)
        {
            Console.Error.WriteLine("Falha no smoke test de tradução/busca global no mock.");
            return 1;
        }

        var estadosPresentes = controller.ListarWatchlistSnapshot()
            .SelectMany(w => w.Episodes)
            .Select(e => e.Status)
            .ToHashSet();

        if (estadosPresentes.Count < 8)
        {
            Console.Error.WriteLine($"Cobertura de estados no mock incompleta: {estadosPresentes.Count}/8.");
            return 1;
        }

        var cfgVm = new ConfiguracoesViewModel(controller);
        await cfgVm.Armazenamento.AtualizarDiagnosticoAsync().ConfigureAwait(false);
        var cands = await controller.ListarCandidatosEpisodioAsync("ep-182587-6").ConfigureAwait(false);
        var relatorio = DiagnosticFormatter.FormatarRelatorio(controller.ColetarDiagnosticoAmbiente());
        var bannerUp = UpdatePresenter.ApresentarBanner(
            new ResultadoVerificacaoAtualizacao("ace", InfoVersao.Numero, "2.1.0", Disponivel: true, PodeAutoAtualizar: true));
        var recMock = await controller.ReconciliarBatchObraAsync(21519).ConfigureAwait(false);
        if (cfgVm.Ferramentas.TotalProntas < 4 || cfgVm.Armazenamento.Diagnostico.BytesLivresVolume <= 0
            || cands.Count == 0 || string.IsNullOrWhiteSpace(relatorio) || !bannerUp.Visivel || recMock.ArquivosMapeados <= 0)
        {
            Console.Error.WriteLine("Validação mock de configurações/releases/diagnóstico/batch falhou.");
            return 1;
        }

        Console.WriteLine($"Grade mock: {vm.GradeFiltrada.Count} animes | Watchlist mock: {vm.WatchlistFiltrada.Count} animes | Estados: {estadosPresentes.Count}/8 | Tools: {cfgVm.Ferramentas.TotalProntas}/4 | Releases: {cands.Count}");
        Console.WriteLine("ACE (.NET 10) Mock Check [OK]");
        return 0;
    }

    private static async Task<int> ExecutarDiagnosticoAsync()
    {
        var store = new EnvJsonConfigStore();
        var cfg = store.Carregar();
        var projetoDir = store.ObterDiretorioProjeto();
        var detector = new DetectorFerramentas(projetoDir);

        var schemaInfo = "pronto para criação";
        var journalInfo = "N/A";
        if (File.Exists(cfg.DbPath))
        {
            using var repo = new SqliteRepository(cfg.DbPath);
            schemaInfo = $"v{repo.ObterVersaoSchema()}";
            journalInfo = repo.ObterJournalMode();
        }

        var qbDet = string.IsNullOrWhiteSpace(cfg.QbExePath)
            ? detector.DetectarQBittorrent()
            : new ResultadoDeteccao(cfg.QbExePath, File.Exists(cfg.QbExePath) ? DetectorFerramentas.OrigemPersonalizado : DetectorFerramentas.OrigemAusente);
        var tradDet = string.IsNullOrWhiteSpace(cfg.TradutorExePath)
            ? detector.DetectarTradutor()
            : new ResultadoDeteccao(cfg.TradutorExePath, File.Exists(cfg.TradutorExePath) ? DetectorFerramentas.OrigemPersonalizado : DetectorFerramentas.OrigemAusente, cfg.TradutorPythonPath);
        var mkvDet = detector.DetectarMkvToolNix();
        var mpcDet = string.IsNullOrWhiteSpace(cfg.MpchcExePath)
            ? detector.DetectarMpchc()
            : new ResultadoDeteccao(cfg.MpchcExePath, File.Exists(cfg.MpchcExePath) ? DetectorFerramentas.OrigemPersonalizado : DetectorFerramentas.OrigemAusente);

        using var qb = new QBittorrentWebUiAdapter(cfg.QbUrl, cfg.QbUsername, cfg.QbPassword, cfg.QbCategory);
        var qbDiag = await qb.DiagnosticarConexaoAsync().ConfigureAwait(false);
        var qbStatus = qbDiag.Ok
            ? $"ONLINE ({cfg.QbUrl}, {qbDiag.VersaoApp ?? "OK"})"
            : $"OFFLINE ({cfg.QbUrl}) ({cfg.QbModo.ToWire()}, {qbDiag.Codigo.ToWire()})";

        Console.WriteLine("ACE (.NET 10) Diagnostics [OK]");
        Console.WriteLine($"  Projeto    : {projetoDir}");
        Console.WriteLine($"  Biblioteca : {cfg.LibraryDir}");
        Console.WriteLine($"  Banco WAL  : {cfg.DbPath} (schema={schemaInfo}, journal={journalInfo})");
        Console.WriteLine($"  qBittorrent: {qbStatus} [bin={(qbDet.Encontrado ? "DISPONIVEL" : "AUSENTE")}]");
        Console.WriteLine($"  Tradutor   : {(tradDet.Encontrado ? $"DISPONIVEL ({tradDet.Origem})" : "AUSENTE")}");
        Console.WriteLine($"  MKVToolNix : {(mkvDet.Encontrado ? $"DISPONIVEL ({mkvDet.Origem})" : "AUSENTE")}");
        Console.WriteLine($"  MPC-HC     : {(mpcDet.Encontrado ? $"DISPONIVEL ({mpcDet.Origem})" : "AUSENTE")}");
        return 0;
    }

    private sealed class HeadlessGuiPort : IInterfaceGraficaPort
    {
        public void Dispatch(Action callback) => callback();
        public void Schedule(int delayMs, Action callback) { }
        public void Run() { }
        public void Close() { }
    }
}
