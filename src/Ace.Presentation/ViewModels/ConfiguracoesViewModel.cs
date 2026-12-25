using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation.ViewModels;

/// <summary>ViewModel Zero-GUI do Modal de Configurações (Geral, Armazenamento, Integrações, Atalhos e Sobre).</summary>
public sealed class ConfiguracoesViewModel : ViewModelBase
{
    private readonly IAppControllerPort _controller;
    private ConfiguracaoSistema _draft;
    private DiagnosticoFerramentasDto _ferramentas;
    private Dictionary<string, string> _atalhos;
    private string _statusIntegracoes = string.Empty;
    private string _statusAtualizacao = $"Versão atual: v{InfoVersao.Numero}";
    private double _progressoAtualizacao;
    private bool _ocupado;
    private ResultadoVerificacaoAtualizacao? _verificacaoAce;
    private ResultadoVerificacaoAtualizacao? _verificacaoTradutor;
    private PlanoAplicacaoAtualizacao? _planoAce;

    public ConfiguracoesViewModel(IAppControllerPort controller)
    {
        _controller = controller ?? throw new ArgumentNullException(nameof(controller));
        _draft = controller.ObterConfiguracaoAtual();
        _ferramentas = controller.DetectarFerramentas();
        _atalhos = ShortcutsCatalog.Normalizar(_draft.Shortcuts);
        Armazenamento = new ArmazenamentoViewModel(controller) { DestinoMigracao = _draft.LibraryDir };
    }

    public ArmazenamentoViewModel Armazenamento { get; }
    public ConfiguracaoSistema Draft { get => _draft; set => SetField(ref _draft, value); }
    public DiagnosticoFerramentasDto Ferramentas { get => _ferramentas; private set => SetField(ref _ferramentas, value); }
    public IReadOnlyDictionary<string, string> Atalhos => _atalhos;
    public string StatusIntegracoes { get => _statusIntegracoes; set => SetField(ref _statusIntegracoes, value); }
    public string StatusAtualizacao { get => _statusAtualizacao; set => SetField(ref _statusAtualizacao, value); }
    public double ProgressoAtualizacao { get => _progressoAtualizacao; set => SetField(ref _progressoAtualizacao, value); }
    public bool Ocupado { get => _ocupado; private set => SetField(ref _ocupado, value); }
    public ResultadoVerificacaoAtualizacao? VerificacaoAce { get => _verificacaoAce; private set => SetField(ref _verificacaoAce, value); }
    public ResultadoVerificacaoAtualizacao? VerificacaoTradutor { get => _verificacaoTradutor; private set => SetField(ref _verificacaoTradutor, value); }
    public PlanoAplicacaoAtualizacao? PlanoAce { get => _planoAce; private set => SetField(ref _planoAce, value); }
    public string VersaoTexto => InfoVersao.RotuloSobre;

    public void AtualizarDraft(Func<ConfiguracaoSistema, ConfiguracaoSistema> atualizar)
        => Draft = atualizar(Draft);

    public void DefinirAtalho(string chave, string? sequencia)
    {
        if (string.IsNullOrWhiteSpace(chave))
        {
            return;
        }
        _atalhos[chave] = ShortcutsCatalog.NormalizarSequencia(sequencia);
        RaisePropertyChanged(nameof(Atalhos));
    }

    public void RestaurarAtalhosPadrao()
    {
        _atalhos = ShortcutsCatalog.CriarMapaPadrao();
        RaisePropertyChanged(nameof(Atalhos));
    }

    public void Salvar()
    {
        var consolidado = Draft with
        {
            Tema = ThemeTokens.ResolverChaveTema(Draft.Tema),
            Shortcuts = new Dictionary<string, string>(_atalhos, StringComparer.Ordinal)
        };
        _controller.SalvarConfiguracao(consolidado);
        Draft = _controller.ObterConfiguracaoAtual();
    }

    public void RecarregarFerramentas() => Ferramentas = _controller.DetectarFerramentas();

    public Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(CancellationToken ct = default)
        => TestarConexaoQbCoreAsync(null, ct);

    public Task<DiagnosticoConexaoDownloader> TestarConexaoQbAsync(
        ConfiguracaoSistema configTransitoria,
        CancellationToken ct = default)
        => TestarConexaoQbCoreAsync(configTransitoria, ct);

    private async Task<DiagnosticoConexaoDownloader> TestarConexaoQbCoreAsync(
        ConfiguracaoSistema? configTransitoria,
        CancellationToken ct)
    {
        Ocupado = true;
        StatusIntegracoes = "Testando conexão com qBittorrent WebUI...";
        try
        {
            var diag = configTransitoria is null
                ? await _controller.TestarConexaoQbAsync(ct).ConfigureAwait(false)
                : await _controller.TestarConexaoQbAsync(configTransitoria, ct).ConfigureAwait(false);
            StatusIntegracoes = diag.Ok
                ? $"Conectado ({diag.VersaoApp ?? "qBittorrent"}) em {diag.UrlTestada}."
                : $"Falha: {diag.Mensagem}";
            return diag;
        }
        finally { Ocupado = false; }
    }

    public async Task<(bool Iniciado, string Mensagem)> IniciarQbGerenciadoAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        StatusIntegracoes = "Iniciando qBittorrent em perfil Zero-Config...";
        try
        {
            var res = await _controller.IniciarQbGerenciadoAsync(ct).ConfigureAwait(false);
            StatusIntegracoes = res.Mensagem;
            return res;
        }
        finally { Ocupado = false; }
    }

    public async Task AtualizarTradutorAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var caminho = await _controller.AtualizarTradutorAsync((p, m) =>
            {
                ProgressoAtualizacao = p * 100.0;
                StatusAtualizacao = m;
            }, ct).ConfigureAwait(false);
            RecarregarFerramentas();
            StatusAtualizacao = $"Tradutor atualizado em: {caminho}";
        }
        finally { Ocupado = false; }
    }

    public async Task BaixarTradutorAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var caminho = await _controller.BaixarTradutorPortatilAsync((p, m) =>
            {
                ProgressoAtualizacao = p * 100.0;
                StatusIntegracoes = m;
            }, ct).ConfigureAwait(false);
            RecarregarFerramentas();
            StatusIntegracoes = $"Tradutor pronto em: {caminho}";
        }
        finally { Ocupado = false; }
    }

    public async Task BaixarMpchcAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var caminho = await _controller.BaixarMpchcPortatilAsync((p, m) =>
            {
                ProgressoAtualizacao = p * 100.0;
                StatusIntegracoes = m;
            }, ct).ConfigureAwait(false);
            RecarregarFerramentas();
            StatusIntegracoes = $"MPC-HC pronto em: {caminho}";
        }
        finally { Ocupado = false; }
    }

    public async Task<bool> InstalarViaWingetAsync(string ferramenta, CancellationToken ct = default)
    {
        Ocupado = true;
        StatusIntegracoes = $"Instalando {ferramenta} via Winget...";
        try
        {
            var ok = await _controller.InstalarViaWingetAsync(ferramenta, ct).ConfigureAwait(false);
            RecarregarFerramentas();
            StatusIntegracoes = ok ? $"{ferramenta} instalado via Winget." : $"Não foi possível instalar {ferramenta} via Winget.";
            return ok;
        }
        finally { Ocupado = false; }
    }

    public async Task VerificarAtualizacoesAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        StatusAtualizacao = "Consultando releases no GitHub...";
        try
        {
            VerificacaoAce = await _controller.VerificarAtualizacaoAceAsync(ct).ConfigureAwait(false);
            VerificacaoTradutor = await _controller.VerificarAtualizacaoTradutorAsync(ct).ConfigureAwait(false);
            StatusAtualizacao = VerificacaoAce.Disponivel
                ? $"Nova versão disponível: v{VerificacaoAce.VersaoDisponivel} (atual: v{VerificacaoAce.VersaoAtual})."
                : (!string.IsNullOrWhiteSpace(VerificacaoAce.Erro)
                    ? $"Verificação: {VerificacaoAce.Erro}"
                    : $"ACE já está na versão mais recente (v{VerificacaoAce.VersaoAtual}).");
        }
        finally { Ocupado = false; }
    }

    public async Task<PlanoAplicacaoAtualizacao?> PrepararAtualizacaoAceAsync(CancellationToken ct = default)
    {
        if (VerificacaoAce is null || !VerificacaoAce.Disponivel) { return null; }
        Ocupado = true;
        try
        {
            PlanoAce = await _controller.PrepararAtualizacaoAceAsync(VerificacaoAce, (p, m) =>
            {
                ProgressoAtualizacao = p * 100.0;
                StatusAtualizacao = m;
            }, ct).ConfigureAwait(false);
            StatusAtualizacao = $"Pacote v{PlanoAce.VersaoDestino} validado por SHA-256 e pronto para aplicar.";
            return PlanoAce;
        }
        finally { Ocupado = false; }
    }

    public bool AplicarAtualizacaoAce() => PlanoAce is not null && _controller.AplicarAtualizacaoAce(PlanoAce);
    public bool AbrirUrl(string url) => _controller.AbrirUrl(url);
}
