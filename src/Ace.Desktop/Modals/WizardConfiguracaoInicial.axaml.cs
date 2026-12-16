using Ace.Desktop.Infra;
using Ace.Domain;
using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Media;

namespace Ace.Desktop.Modals;

/// <summary>Assistente Inicial Bloqueante garantindo 4/4 dependências antes do agendador.</summary>
public sealed partial class WizardConfiguracaoInicial : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly bool _modoBloqueante;
    private bool _preparando;
    private bool _encerramentoPermitido;
    private bool _inicializando;

    public WizardConfiguracaoInicial()
        : this(new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true))
    {
    }

    public WizardConfiguracaoInicial(MainWindowViewModel vm, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _modoBloqueante = WizardInicialPresenter.DeveExibirWizardBloqueante(
            _vm.StatusSistema, _vm.Controller.ObterConfiguracaoAtual(), _vm.ModoMock);
        InitializeComponent();
        Icon = owner?.Icon ?? ThemeResourceApplier.CarregarIconeApp();
        if (owner is not null)
        {
            ThemeResourceApplier.AplicarNoDicionario(Resources, _vm.PaletaAtual);
        }

        _inicializando = true;
        try
        {
            var cfg = vm.Controller.ObterConfiguracaoAtual();
            TxtPastaBib.Text = cfg.LibraryDir;
            TxtPastaTemp.Text = cfg.TempDownloadsDir;
            var unica = cfg.QbModo == ModoQBittorrent.Avancado;
            RadioQbDuasInstancias.IsChecked = !unica;
            RadioQbInstanciaUnica.IsChecked = unica;
            TxtWizQbUrl.Text = unica && !string.IsNullOrWhiteSpace(cfg.QbUrl)
                ? cfg.QbUrl
                : "http://127.0.0.1:8080";
            TxtWizQbUsuario.Text = unica ? cfg.QbUsername : string.Empty;
            TxtWizQbSenha.Text = unica ? cfg.QbPassword : string.Empty;
            AtualizarVisibilidadeModoQbWizard();
        }
        finally
        {
            _inicializando = false;
        }
        AtualizarEspacoLivre();
        AtualizarChecklist();
        Closing += OnWizardClosing;
    }

    private void OnWizardClosing(object? sender, WindowClosingEventArgs e)
    {
        if (!_modoBloqueante || _encerramentoPermitido) { return; }
        var eval = WizardInicialPresenter.AvaliarWizard(_vm.StatusSistema);
        if (!eval.Bloqueado) { return; }
        e.Cancel = true;
        TxtStatusWizard.Text = "Conclua os 4 pré-requisitos ou clique em \"Sair do ACE\" para fechar o aplicativo.";
        TxtAvisoFechamento1.Text = "Atenção: conclua as 4 dependências no próximo passo ou clique em \"Sair do ACE\".";
    }

    private void AtualizarChecklist()
    {
        _vm.RecarregarSnapshot();
        var eval = WizardInicialPresenter.AvaliarWizard(_vm.StatusSistema);
        var paleta = _vm.PaletaAtual;
        TxtTituloWizard.Text = eval.Titulo;
        TxtSubtituloWizard.Text = eval.Subtitulo;
        BtnAvancarPasso3.IsEnabled = !eval.Bloqueado;
        if (!eval.Bloqueado) { _encerramentoPermitido = true; }

        PainelChecklist.Children.Clear();
        foreach (var item in eval.Itens)
        {
            var corStatus = Brush.Parse(item.Pronto ? paleta.DestaqueVerde : paleta.DestaqueAmbar);
            var direita = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, VerticalAlignment = VerticalAlignment.Center };
            if (!item.Pronto)
            {
                var btnAcao = CriarBotaoAcaoItem(item.Chave);
                if (btnAcao is not null) { direita.Children.Add(btnAcao); }
            }
            direita.Children.Add(CriarBadgeStatus(item.Detalhe, corStatus, paleta));
            DockPanel.SetDock(direita, Dock.Right);

            var card = new Border
            {
                Background = Brush.Parse(paleta.FundoCard),
                BorderBrush = corStatus,
                BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(paleta.RaioBotao),
                Padding = new Thickness(12, 10),
                Child = new DockPanel
                {
                    Children =
                    {
                        direita,
                        new StackPanel
                        {
                            Spacing = 2,
                            Children =
                            {
                                new TextBlock { Text = item.Titulo, FontWeight = FontWeight.SemiBold, FontSize = 14 },
                                new TextBlock { Text = item.Descricao, FontSize = 12, Foreground = Brush.Parse(paleta.TextoSecundario), TextWrapping = TextWrapping.Wrap }
                            }
                        }
                    }
                }
            };
            PainelChecklist.Children.Add(card);
        }
    }

    private static Border CriarBadgeStatus(string detalhe, IBrush cor, ThemePalette paleta) => new()
    {
        BorderBrush = cor,
        BorderThickness = new Thickness(1),
        CornerRadius = new CornerRadius(Math.Min(4, paleta.RaioBotao)),
        Padding = new Thickness(8, 3),
        VerticalAlignment = VerticalAlignment.Center,
        Child = new TextBlock { Text = detalhe, FontSize = 11, FontWeight = FontWeight.Bold, Foreground = cor },
    };

    private Button? CriarBotaoAcaoItem(string chave) => chave.ToLowerInvariant() switch
    {
        "qb" or "qbittorrent" => _vm.Controller.ObterConfiguracaoAtual().QbModo == ModoQBittorrent.Avancado
            ? CriarBotao("Testar Conexão", () => ExecutarAcaoItemAsync("qbittorrent"))
            : CriarBotao("Iniciar Instância ACE", () => ExecutarAcaoItemAsync("qbittorrent")),
        "tdl" or "tradutor" => CriarBotao("Baixar TDL", () => ExecutarAcaoItemAsync("tradutor")),
        "mpchc" => CriarBotao("Baixar MPC-HC", () => ExecutarAcaoItemAsync("mpchc")),
        "mkv" or "mkvtoolnix" => CriarBotao("Instalar MKVToolNix", () => ExecutarAcaoItemAsync("mkvtoolnix")),
        _ => null,
    };

    private static Button CriarBotao(string texto, Func<Task> acao)
    {
        var btn = new Button { Content = texto, Padding = new Thickness(10, 4), FontSize = 11 };
        btn.Click += (_, _) => _ = acao();
        return btn;
    }

    private void AtualizarEspacoLivre()
    {
        try
        {
            var pasta = (TxtPastaBib.Text ?? string.Empty).Trim();
            var raiz = string.IsNullOrWhiteSpace(pasta) ? null : Path.GetPathRoot(Path.GetFullPath(pasta));
            if (!string.IsNullOrWhiteSpace(raiz))
            {
                var drive = new DriveInfo(raiz);
                if (drive.IsReady)
                {
                    TxtEspacoLivreBib.Text = $"Espaço livre no volume ({drive.Name.TrimEnd('\\')}): {Formatadores.FormatarTamanhoBytes(drive.AvailableFreeSpace)}";
                    return;
                }
            }
        }
        catch
        {
            // Ignora caminho parcial enquanto o usuário digita.
        }
        TxtEspacoLivreBib.Text = "Espaço livre no volume: --";
    }
}
