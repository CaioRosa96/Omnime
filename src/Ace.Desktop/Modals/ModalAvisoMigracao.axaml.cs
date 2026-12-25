using Ace.Desktop.Infra;
using Ace.Domain;
using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Modal orientativo de migração de arquivos ao alterar o diretório da Biblioteca.</summary>
public sealed partial class ModalAvisoMigracao : Window
{
    private readonly ConfiguracoesViewModel _cfgVm;
    private readonly string _novaPasta;

    public ModalAvisoMigracao()
        : this(new ConfiguracoesViewModel(new MockAppController()), string.Empty, string.Empty)
    {
    }

    public ModalAvisoMigracao(
        ConfiguracoesViewModel cfgVm,
        string pastaAnterior,
        string novaPasta,
        Window? owner = null)
    {
        _cfgVm = cfgVm ?? throw new ArgumentNullException(nameof(cfgVm));
        _novaPasta = novaPasta.Trim();
        InitializeComponent();
        Icon = owner?.Icon ?? ThemeResourceApplier.CarregarIconeApp();
        if (owner is not null)
        {
            ThemeResourceApplier.AplicarNoDicionario(Resources, ThemeTokens.ObterPaleta(_cfgVm.Draft.Tema));
        }

        TxtResumoOrigemDestino.Text = $"Origem: {pastaAnterior}\nDestino: {_novaPasta}";
        var av = _cfgVm.Armazenamento.AvaliarMigracao(_novaPasta);
        TxtAvaliacaoMigracao.Text = av.Success
            ? $"{av.Message} ({Formatadores.FormatarTamanhoBytes(av.RequiredBytes)} necessários; {Formatadores.FormatarTamanhoBytes(av.AvailableBytes)} disponíveis)."
            : av.Message;
        BtnMigrarAgora.IsEnabled = av.Success && av.HasEnoughSpace;
    }

    public bool ApenasAlterouCaminho { get; private set; }
    public bool MigrouComSucesso { get; private set; }

    private void OnCancelarClick(object? sender, RoutedEventArgs e) => Close(false);

    private void OnApenasSalvarClick(object? sender, RoutedEventArgs e)
    {
        ApenasAlterouCaminho = true;
        Close(true);
    }

    private async void OnMigrarAgoraClick(object? sender, RoutedEventArgs e)
    {
        BtnMigrarAgora.IsEnabled = false;
        BtnApenasSalvar.IsEnabled = false;
        BarProgressoMigracao.IsVisible = true;
        try
        {
            var res = await _cfgVm.Armazenamento.ExecutarMigracaoAsync().ConfigureAwait(true);
            TxtAvaliacaoMigracao.Text = res.Message;
            if (res.Success)
            {
                _cfgVm.AtualizarDraft(c => c with
                {
                    LibraryDir = res.NewLibraryDir,
                    TempDownloadsDir = res.TempDownloadsDir,
                });
                MigrouComSucesso = true;
                Close(true);
            }
        }
        finally
        {
            BarProgressoMigracao.IsVisible = false;
            BtnMigrarAgora.IsEnabled = true;
            BtnApenasSalvar.IsEnabled = true;
        }
    }
}
