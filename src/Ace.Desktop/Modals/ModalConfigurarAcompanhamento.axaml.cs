using Ace.Domain;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Modal exibido ao seguir um anime para escolher modo On-Demand, Faixa ou Padrão.</summary>
public sealed partial class ModalConfigurarAcompanhamento : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly AnimeSeasonCardDto _card;

    public ModalConfigurarAcompanhamento() : this(
        new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true),
        new AnimeSeasonCardDto(0, "Preview", null, 12, "", null, null, null, "--:--", 0, false))
    {
    }

    public ModalConfigurarAcompanhamento(MainWindowViewModel vm, AnimeSeasonCardDto card, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _card = card ?? throw new ArgumentNullException(nameof(card));
        InitializeComponent();
        if (owner is not null)
        {
            foreach (var (k, v) in owner.Resources) { Resources[k] = v; }
            FontFamily = owner.FontFamily;
        }

        TxtTituloAnime.Text = card.Title;
        TxtTotalEps.Text = card.TotalEpisodes is > 0
            ? $"Total previsto: {card.TotalEpisodes} episódio(s)"
            : "Total de episódios em aberto";

        ComboResolucao.ItemsSource = ProfileOptions.ResolucoesPerfil;
        ComboResolucao.SelectedIndex = 0;
        ComboCodec.ItemsSource = ProfileOptions.CodecsPerfil;
        ComboCodec.SelectedIndex = 0;
        ComboPreferirBatch.ItemsSource = ProfileOptions.OpcoesPreferirBatch.Select(b => b.Rotulo).ToArray();
        ComboPreferirBatch.SelectedIndex = 0;
        AtualizarCamposFaixa();
    }

    private void OnModoChanged(object? sender, RoutedEventArgs e) => AtualizarCamposFaixa();

    private void AtualizarCamposFaixa()
    {
        if (TxtFaixaInicio is null || TxtFaixaFim is null) { return; }
        var ehFaixa = RadioFaixa.IsChecked == true;
        TxtFaixaInicio.IsEnabled = ehFaixa;
        TxtFaixaFim.IsEnabled = ehFaixa;
    }

    private void OnCancelarClick(object? sender, RoutedEventArgs e) => Close();

    private async void OnConfirmarClick(object? sender, RoutedEventArgs e)
    {
        var modo = RadioFaixa.IsChecked == true
            ? ModoDownload.Faixa
            : (RadioPadrao.IsChecked == true ? ModoDownload.Padrao : ModoDownload.OnDemand);

        var inicio = ProfileOptions.ParseInteiroOpcional(TxtFaixaInicio.Text, 1) ?? 1;
        var fim = ProfileOptions.ParseInteiroOpcional(TxtFaixaFim.Text, 1);
        if (modo == ModoDownload.Faixa && fim.HasValue && fim.Value < inicio)
        {
            TxtErro.Text = "Na faixa customizada, o episódio final não pode ser menor que o inicial.";
            TxtErro.IsVisible = true;
            return;
        }

        var idxBatch = Math.Clamp(ComboPreferirBatch.SelectedIndex, 0, ProfileOptions.OpcoesPreferirBatch.Count - 1);
        var perfil = new SearchProfile
        {
            ModoDownload = modo,
            OnDemandJanela = 3,
            FaixaInicio = inicio,
            FaixaFim = modo == ModoDownload.Faixa ? fim : null,
            Resolution = ComboResolucao.SelectedItem as string ?? "1080p",
            Codec = ComboCodec.SelectedItem as string ?? "Qualquer",
            PreferirBatch = ProfileOptions.OpcoesPreferirBatch[idxBatch].Valor
        };

        BtnConfirmar.IsEnabled = false;
        try
        {
            await _vm.AdicionarAnimeComPerfilAsync(_card.AnilistId, perfil).ConfigureAwait(true);
            Close();
        }
        catch (Exception ex)
        {
            TxtErro.Text = $"Falha ao adicionar anime: {ex.Message}";
            TxtErro.IsVisible = true;
            BtnConfirmar.IsEnabled = true;
        }
    }
}
