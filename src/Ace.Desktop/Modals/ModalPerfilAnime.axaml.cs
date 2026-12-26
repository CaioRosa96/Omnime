using Ace.Domain;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Modals;

/// <summary>Modal de edição do SearchProfile de uma obra acompanhada na Watchlist.</summary>
public sealed partial class ModalPerfilAnime : Window
{
    private readonly MainWindowViewModel _vm;
    private readonly TrackedAnimeDto _anime;

    public ModalPerfilAnime() : this(
        new MainWindowViewModel(new MockAppController(), new AvaloniaUiDispatcher(null), true),
        new TrackedAnimeDto(0, "Preview", new SearchProfile(), null, [], 0, 0, "Padrão"))
    {
    }

    public ModalPerfilAnime(MainWindowViewModel vm, TrackedAnimeDto anime, Window? owner = null)
    {
        _vm = vm ?? throw new ArgumentNullException(nameof(vm));
        _anime = anime ?? throw new ArgumentNullException(nameof(anime));
        InitializeComponent();
        HerdarRecursosTema(owner);
        PreencherCampos();
    }

    private void HerdarRecursosTema(Window? owner)
    {
        if (owner is null) { return; }
        foreach (var (k, v) in owner.Resources) { Resources[k] = v; }
        FontFamily = owner.FontFamily;
    }

    private void PreencherCampos()
    {
        var p = _anime.Profile;
        TxtTituloAnime.Text = _anime.CanonicalTitle;

        ComboModo.ItemsSource = ProfileOptions.ModosDownload.Select(m => m.Rotulo).ToArray();
        ComboModo.SelectedIndex = Math.Max(0, ProfileOptions.ModosDownload.ToList().FindIndex(m => m.Valor == p.ModoDownload));

        ComboResolucao.ItemsSource = ProfileOptions.ResolucoesPerfil;
        ComboResolucao.SelectedItem = ProfileOptions.ResolucoesPerfil.FirstOrDefault(r => string.Equals(r, p.Resolution, StringComparison.OrdinalIgnoreCase)) ?? "1080p";

        ComboCodec.ItemsSource = ProfileOptions.CodecsPerfil;
        ComboCodec.SelectedItem = ProfileOptions.CodecsPerfil.FirstOrDefault(c => string.Equals(c, p.Codec, StringComparison.OrdinalIgnoreCase)) ?? "Qualquer";

        ComboIdioma.ItemsSource = ProfileOptions.IdiomasLegenda;
        ComboIdioma.SelectedItem = ProfileOptions.IdiomasLegenda.FirstOrDefault(l => string.Equals(l, p.TargetSubtitleLang, StringComparison.OrdinalIgnoreCase)) ?? "pt-br";

        ComboRecap.ItemsSource = ProfileOptions.PoliticasRecap.Select(r => r.Rotulo).ToArray();
        ComboRecap.SelectedIndex = Math.Max(0, ProfileOptions.PoliticasRecap.ToList().FindIndex(r => r.Valor == p.RecapPolicy));

        ComboPreferirBatch.ItemsSource = ProfileOptions.OpcoesPreferirBatch.Select(b => b.Rotulo).ToArray();
        ComboPreferirBatch.SelectedIndex = Math.Max(0, ProfileOptions.OpcoesPreferirBatch.ToList().FindIndex(b => b.Valor == p.PreferirBatch));
        ChkDublado.IsChecked = p.PreferirDublado;

        TxtJanelaOnDemand.Text = p.OnDemandJanela.ToString();
        TxtFaixaInicio.Text = p.FaixaInicio.ToString();
        TxtFaixaFim.Text = p.FaixaFim?.ToString() ?? string.Empty;
        TxtEpisodioInicial.Text = p.StartFromEpisode.ToString();
        ChkWhisper.IsChecked = p.EnableWhisper;
        TxtGruposCsv.Text = string.Join(", ", p.PreferredGroups);
        TxtAliasesCsv.Text = string.Join(", ", p.CustomAliases);

        AtualizarHabilitacaoCamposModo();
    }

    private void OnModoChanged(object? sender, SelectionChangedEventArgs e)
        => AtualizarHabilitacaoCamposModo();

    private void AtualizarHabilitacaoCamposModo()
    {
        var idx = ComboModo.SelectedIndex;
        var modo = idx >= 0 && idx < ProfileOptions.ModosDownload.Count
            ? ProfileOptions.ModosDownload[idx].Valor
            : ModoDownload.Padrao;
        TxtJanelaOnDemand.IsEnabled = modo == ModoDownload.OnDemand;
        TxtFaixaInicio.IsEnabled = modo == ModoDownload.Faixa;
        TxtFaixaFim.IsEnabled = modo == ModoDownload.Faixa;
    }

    private void OnSalvarClick(object? sender, RoutedEventArgs e)
    {
        var modo = ProfileOptions.ModosDownload[Math.Clamp(ComboModo.SelectedIndex, 0, ProfileOptions.ModosDownload.Count - 1)].Valor;
        var recap = ProfileOptions.PoliticasRecap[Math.Clamp(ComboRecap.SelectedIndex, 0, ProfileOptions.PoliticasRecap.Count - 1)].Valor;
        var prefBatch = ProfileOptions.OpcoesPreferirBatch[Math.Clamp(ComboPreferirBatch.SelectedIndex, 0, ProfileOptions.OpcoesPreferirBatch.Count - 1)].Valor;

        var novo = new SearchProfile(
            preferredGroups: ProfileOptions.ParseListaCsv(TxtGruposCsv.Text),
            resolution: ComboResolucao.SelectedItem as string ?? "1080p",
            codec: ComboCodec.SelectedItem as string ?? "Qualquer",
            targetSubtitleLang: ComboIdioma.SelectedItem as string ?? "pt-br",
            recapPolicy: recap,
            enableWhisper: ChkWhisper.IsChecked == true,
            customAliases: ProfileOptions.ParseListaCsv(TxtAliasesCsv.Text),
            startFromEpisode: ProfileOptions.ParseInteiroOpcional(TxtEpisodioInicial.Text, 1) ?? 1,
            modoDownload: modo,
            onDemandJanela: ProfileOptions.ParseInteiroOpcional(TxtJanelaOnDemand.Text, 1) ?? 3,
            faixaInicio: ProfileOptions.ParseInteiroOpcional(TxtFaixaInicio.Text, 1) ?? 1,
            faixaFim: ProfileOptions.ParseInteiroOpcional(TxtFaixaFim.Text, 1),
            preferirBatch: prefBatch,
            preferirDublado: ChkDublado.IsChecked == true);

        _vm.SalvarPerfilAnime(_anime.AnilistId, novo);
        Close();
    }

    private void OnCancelarClick(object? sender, RoutedEventArgs e) => Close();
}
