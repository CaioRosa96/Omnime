using Ace.Presentation;
using Ace.Presentation.ViewModels;
using Avalonia.Controls;

namespace Ace.Desktop.Modals.ConfigTabs;

/// <summary>Aba Geral do Modal de Configurações (tema, tradução, exclusão automática e DevMode).</summary>
public sealed partial class AbaConfigGeralView : UserControl
{
    private ConfiguracoesViewModel? _vm;

    public AbaConfigGeralView()
    {
        InitializeComponent();
    }

    public void Vincular(ConfiguracoesViewModel vm)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        var opcoes = ThemeTokens.ObterOpcoesTemas().ToArray();
        ComboTema.ItemsSource = opcoes.Select(t => t.Rotulo).ToArray();
        var chaveAtual = ThemeTokens.ResolverChaveTema(vm.Draft.Tema);
        var idx = Array.FindIndex(opcoes, t => t.Chave == chaveAtual);
        ComboTema.SelectedIndex = idx >= 0 ? idx : 0;

        ChkAutoTraduzir.IsChecked = vm.Draft.AutoTranslateSynopses;
        ChkAutoExcluir.IsChecked = vm.Draft.AutoDeleteWatchedVideo;
        ChkVerificarUpdates.IsChecked = vm.Draft.VerificarAtualizacoesAuto;
        ChkDevMode.IsChecked = vm.Draft.DevMode;
    }

    public void AplicarNoDraft()
    {
        if (_vm is null) { return; }
        var opcoes = ThemeTokens.ObterOpcoesTemas();
        var tema = ComboTema.SelectedIndex >= 0 && ComboTema.SelectedIndex < opcoes.Count
            ? opcoes[ComboTema.SelectedIndex].Chave
            : _vm.Draft.Tema;

        _vm.AtualizarDraft(cfg => cfg with
        {
            Tema = tema,
            AutoTranslateSynopses = ChkAutoTraduzir.IsChecked == true,
            AutoDeleteWatchedVideo = ChkAutoExcluir.IsChecked == true,
            VerificarAtualizacoesAuto = ChkVerificarUpdates.IsChecked == true,
            DevMode = ChkDevMode.IsChecked == true
        });
    }
}
