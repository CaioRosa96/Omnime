using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation;

/// <summary>Subcontrato responsável por tema, agendador e configurações persistidas.</summary>
public interface IConfiguracaoControllerPort
{
    SystemStatusDto ObterStatusSistema();

    string ObterTemaAtual();

    void SalvarTema(string tema);

    void AlternarScheduler(bool ativo);

    ConfiguracaoSistema ObterConfiguracaoAtual();

    void SalvarConfiguracao(ConfiguracaoSistema novaConfig);

    Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(CancellationToken ct = default);

    Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(
        ConfiguracaoSistema configTransitoria,
        CancellationToken ct = default);

    Task<(bool Iniciado, string Mensagem)> IniciarQbGerenciadoAsync(CancellationToken ct = default);

    string ObterNivelLog();

    void DefinirNivelLog(string nivel);

    bool AbrirUrl(string url);

    bool AbrirPastaLogs();

    bool AbrirPastaBanco();

    bool AbrirPastaCache();

    DiagnosticoAmbienteDto ColetarDiagnosticoAmbiente();

    ResultadoLimpezaCacheDevDto LimparCachesTemporadaESinopses();

    IReadOnlyList<string> ObterLogsRecentes();
}

/// <summary>Subcontrato responsável por otimização em disco, limpeza de sobras, migração e pastas.</summary>
public interface IArmazenamentoControllerPort
{
    Task<ResultadoOtimizacaoBiblioteca> OtimizarHardlinksAsync(CancellationToken ct = default);

    Task<DiagnosticoArmazenamentoDisco> InspecionarArmazenamentoAsync(CancellationToken ct = default);

    Task<ResultadoLimpezaSobrasDisco> LimparSobrasDiscoAsync(
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default);

    Task<ResultadoLimpezaSobrasDisco> LimparSobrasDiscoAsync(
        bool incluirSobrasTemp,
        bool incluirOrfaosBiblioteca,
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default);

    bool PossuiArquivosParaMigrar(string pastaOrigem);

    Task<ResultadoMigracaoBiblioteca> MigrarTempDownloadsLegadoAsync(CancellationToken ct = default);

    ResultadoMigracaoBiblioteca AvaliarMigracaoBiblioteca(string novaPasta);

    Task<ResultadoMigracaoBiblioteca> MigrarBibliotecaAsync(
        string novaPasta,
        CancellationToken ct = default);

    bool AbrirPastaBiblioteca(int? anilistId = null);

    Task<(int Removidos, long BytesLiberados, string Mensagem)> LimparAssistidosObraAsync(
        int anilistId,
        CancellationToken ct = default);

    Task<(int Removidos, long BytesLiberados, string Mensagem)> LimparTodosAssistidosAsync(
        CancellationToken ct = default);
}

/// <summary>Subcontrato responsável por verificação de atualizações e provisionamento de ferramentas sidecar.</summary>
public interface IAtualizacaoFerramentasControllerPort
{
    DiagnosticoFerramentasDto DetectarFerramentas();

    Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoAceAsync(CancellationToken ct = default);

    Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync(CancellationToken ct = default);

    Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(
        ResultadoVerificacaoAtualizacao resultado,
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    bool AplicarAtualizacaoAce(PlanoAplicacaoAtualizacao plano);

    Task<string> BaixarTradutorPortatilAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    Task<string> BaixarMpchcPortatilAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    Task<bool> InstalarViaWingetAsync(string ferramenta, CancellationToken ct = default);

    Task<string> AtualizarTradutorAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    Task<(bool Sucesso, string Mensagem)> PrepararTudoAutomaticamenteAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);
}

/// <summary>Contrato unificado de controle da aplicação exposto à camada de apresentação.</summary>
public interface IAppControllerPort :
    ICatalogoControllerPort,
    IEpisodiosControllerPort,
    IConfiguracaoControllerPort,
    IArmazenamentoControllerPort,
    IAtualizacaoFerramentasControllerPort
{
    event Action<string>? LogEmitido;

    event Action<(int Buscados, int Processados)>? CicloConcluido;

    event Action? EstadoAtualizado;

    bool InicializacaoInicialConcluida { get; }

    void Iniciar();
}
