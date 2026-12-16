using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia.Controls;
using Avalonia.Threading;

namespace Ace.Desktop.Views;

/// <summary>Thumbnail assíncrono com placeholder tipográfico e suporte à virtualização de ListBox.</summary>
public sealed partial class CapaAnimeView : UserControl
{
    private int _animeAtualId;

    public CapaAnimeView()
    {
        InitializeComponent();
        DataContextChanged += OnDataContextChanged;
    }

    private void OnDataContextChanged(object? sender, EventArgs e)
    {
        var (id, titulo, localPath, coverUrl) = DataContext switch
        {
            AnimeSeasonCardDto card => (card.AnilistId, card.Title, card.CoverLocalPath, card.CoverUrl),
            TrackedAnimeDto tracked => (tracked.AnilistId, tracked.CanonicalTitle, tracked.CoverLocalPath, tracked.CoverUrl),
            _ => (0, string.Empty, null, null),
        };

        _animeAtualId = id;
        TxtIniciais.Text = ExtrairIniciais(titulo);
        ImgCapa.Source = null;
        ImgCapa.IsVisible = false;
        TxtIniciais.IsVisible = true;

        if (id <= 0)
        {
            return;
        }

        var emCache = CoverBitmapCache.Shared.TentarObterDoCache(id);
        if (emCache is not null)
        {
            ImgCapa.Source = emCache;
            ImgCapa.IsVisible = true;
            TxtIniciais.IsVisible = false;
            return;
        }

        if (string.IsNullOrWhiteSpace(localPath) && string.IsNullOrWhiteSpace(coverUrl))
        {
            return;
        }

        _ = CarregarAssincronoAsync(id, localPath, coverUrl);
    }

    private async Task CarregarAssincronoAsync(int id, string? localPath, string? coverUrl)
    {
        var bmp = await CoverBitmapCache.Shared.ObterOuCarregarAsync(id, localPath, coverUrl).ConfigureAwait(false);
        if (bmp is null)
        {
            return;
        }

        Dispatcher.UIThread.Post(() =>
        {
            if (_animeAtualId == id)
            {
                ImgCapa.Source = bmp;
                ImgCapa.IsVisible = true;
                TxtIniciais.IsVisible = false;
            }
        });
    }

    private static string ExtrairIniciais(string? titulo)
    {
        if (string.IsNullOrWhiteSpace(titulo))
        {
            return "AC";
        }
        var palavras = titulo.Split(' ', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        if (palavras.Length == 1)
        {
            return palavras[0].Length >= 2
                ? palavras[0][..2].ToUpperInvariant()
                : palavras[0].ToUpperInvariant();
        }
        return $"{char.ToUpperInvariant(palavras[0][0])}{char.ToUpperInvariant(palavras[1][0])}";
    }
}
