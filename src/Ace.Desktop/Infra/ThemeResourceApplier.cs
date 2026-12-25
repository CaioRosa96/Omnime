using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Platform;
using Avalonia.Styling;

namespace Ace.Desktop.Infra;

/// <summary>Aplica tokens do tema ativo globalmente no aplicativo e carrega o ícone oficial.</summary>
public static class ThemeResourceApplier
{
    public static void AplicarNoAplicativo(ThemePalette paleta, Window? janelaPrincipal = null)
    {
        if (Application.Current is { } app)
        {
            app.RequestedThemeVariant = paleta.EhEscuro ? ThemeVariant.Dark : ThemeVariant.Light;
            AplicarNoDicionario(app.Resources, paleta);
        }

        if (janelaPrincipal is not null)
        {
            AplicarNoDicionario(janelaPrincipal.Resources, paleta);
            janelaPrincipal.FontFamily = new FontFamily(paleta.FontePadrao);
            janelaPrincipal.FontSize = paleta.TamanhoBase;
        }
    }

    public static void AplicarNoDicionario(IResourceDictionary resources, ThemePalette paleta)
    {
        AtualizarCor(resources, "AceBgWindow", paleta.FundoJanela);
        AtualizarCor(resources, "AceBgSurface", paleta.FundoSuperficie);
        AtualizarCor(resources, "AceBgCard", paleta.FundoCard);
        AtualizarCor(resources, "AceBgCardHover", paleta.FundoCardHover);
        AtualizarCor(resources, "AceBorderSubtle", paleta.BordaSutil);
        AtualizarCor(resources, "AceBorderStrong", paleta.BordaForte);
        AtualizarCor(resources, "AceTextPrimary", paleta.TextoPrimario);
        AtualizarCor(resources, "AceTextSecondary", paleta.TextoSecundario);
        AtualizarCor(resources, "AceTextInverted", paleta.TextoInvertido);
        AtualizarCor(resources, "AceTextOnAccent", paleta.TextoEmDestaque);
        AtualizarCor(resources, "AceAccentPrimary", paleta.DestaquePrimario);
        AtualizarCor(resources, "AceAccentPrimaryHover", paleta.DestaquePrimarioHover);
        AtualizarCor(resources, "AceAccentGreen", paleta.DestaqueVerde);
        AtualizarCor(resources, "AceAccentAmber", paleta.DestaqueAmbar);
        AtualizarCor(resources, "AceAccentRed", paleta.DestaqueVermelho);
        AtualizarCor(resources, "AceBadgeBg", paleta.BadgeBg);
        AplicarAccentFluent(resources, paleta.DestaquePrimario, paleta.DestaquePrimarioHover);

        resources["AceCornerCard"] = new CornerRadius(paleta.RaioCard);
        resources["AceCornerButton"] = new CornerRadius(paleta.RaioBotao);
        resources["AceCornerBadge"] = new CornerRadius(Math.Min(4, paleta.RaioBotao));
        resources["AceBorderThickness"] = new Thickness(
            paleta.Chave is ThemeTokens.TemaAltoContraste or ThemeTokens.TemaMsDos ? 2 : 1);
        resources["AceFontUi"] = new FontFamily(paleta.FontePadrao);
        resources["AceFontMono"] = new FontFamily(paleta.FonteMono);
        resources["AceFontSizeBase"] = (double)paleta.TamanhoBase;
    }

    public static WindowIcon? CarregarIconeApp()
    {
        string[] uris = ["avares://ACE/Assets/ace.ico", "avares://ACE/Assets/ace.png"];
        foreach (var uriTexto in uris)
        {
            try
            {
                var uri = new Uri(uriTexto);
                if (AssetLoader.Exists(uri))
                {
                    using var stream = AssetLoader.Open(uri);
                    return new WindowIcon(stream);
                }
            }
            catch
            {
                // Ignora indisponibilidade de ativo em ambientes headless de teste.
            }
        }
        return null;
    }

    private static void AtualizarCor(IResourceDictionary resources, string chave, string hex)
    {
        if (Color.TryParse(hex, out var cor))
        {
            resources[chave] = new SolidColorBrush(cor);
        }
    }

    private static void AplicarAccentFluent(IResourceDictionary resources, string hexPrimario, string hexHover)
    {
        if (!Color.TryParse(hexPrimario, out var cor)) { return; }
        var corHover = Color.TryParse(hexHover, out var parsed) ? parsed : cor;
        var brush = new SolidColorBrush(cor);
        var brushHover = new SolidColorBrush(corHover);

        resources["SystemAccentColor"] = cor;
        resources["SystemAccentColorLight1"] = cor;
        resources["SystemAccentColorLight2"] = cor;
        resources["SystemAccentColorLight3"] = cor;
        resources["SystemAccentColorDark1"] = corHover;
        resources["SystemAccentColorDark2"] = corHover;
        resources["SystemAccentColorDark3"] = corHover;
        resources["SystemControlHighlightAccentBrush"] = brush;
        resources["SystemControlForegroundAccentBrush"] = brush;
        resources["CheckBoxCheckBackgroundFillChecked"] = brush;
        resources["CheckBoxCheckBackgroundFillCheckedPointerOver"] = brushHover;
        resources["CheckBoxCheckBackgroundStrokeChecked"] = brush;
        resources["CheckBoxCheckBackgroundStrokeCheckedPointerOver"] = brushHover;
        resources["RadioButtonOuterEllipseCheckedStroke"] = brush;
        resources["RadioButtonOuterEllipseCheckedFill"] = brush;
        resources["TabItemHeaderSelectedPipeFill"] = brush;
    }
}
