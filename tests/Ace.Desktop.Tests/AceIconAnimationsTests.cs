using System.Text.RegularExpressions;
using System.Xml.Linq;

namespace Ace.Desktop.Tests;

public sealed class AceIconAnimationsTests
{
    private static readonly XNamespace AvaloniaNs = "https://github.com/avaloniaui";
    private static readonly XNamespace XamlNs = "http://schemas.microsoft.com/winfx/2006/xaml";

    private static string EncontrarRaizRepo()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "ACE.sln")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return dir!.FullName;
    }

    [Fact]
    public void AceIcons_DeveConterTodasAsSubcamadasAnimaveisComGeometriaValida()
    {
        var caminho = Path.Combine(EncontrarRaizRepo(), "src", "Ace.Desktop", "Assets", "AceIcons.axaml");
        var doc = XDocument.Load(caminho);

        var chaves = doc.Descendants(AvaloniaNs + "StreamGeometry")
            .ToDictionary(
                el => el.Attribute(XamlNs + "Key")?.Value ?? string.Empty,
                el => el.Value.Trim(),
                StringComparer.Ordinal);

        string[] obrigatorias =
        [
            "AceIconCalendar", "AceIconBookmark", "AceIconPlayCircle", "AceIconDownload", "AceIconTerminal",
            "AceIconSearch", "AceIconPalette", "AceIconSettings", "AceIconWrench", "AceIconPause", "AceIconPlay",
            "AceIconPlayCircleRing", "AceIconPlayCircleArrow",
            "AceIconDownloadTray", "AceIconDownloadArrow",
            "AceIconTerminalFrame", "AceIconTerminalCursor",
        ];

        foreach (var chave in obrigatorias)
        {
            Assert.True(chaves.TryGetValue(chave, out var dados), $"Chave ausente em AceIcons.axaml: {chave}");
            Assert.False(string.IsNullOrWhiteSpace(dados), $"Geometria vazia em AceIcons.axaml: {chave}");
            Assert.StartsWith("M ", dados, StringComparison.Ordinal);
        }
    }

    [Fact]
    public void AceIconAnimations_DeveEstarIncluidoNoAppECobrirTodasAsClassesUsadasNasViews()
    {
        var raiz = EncontrarRaizRepo();
        var appXaml = File.ReadAllText(Path.Combine(raiz, "src", "Ace.Desktop", "App.axaml"));
        Assert.Contains("avares://ACE/Assets/AceIconAnimations.axaml", appXaml, StringComparison.Ordinal);

        var animDoc = XDocument.Load(Path.Combine(raiz, "src", "Ace.Desktop", "Assets", "AceIconAnimations.axaml"));
        var seletores = animDoc.Descendants(AvaloniaNs + "Style")
            .Select(el => el.Attribute("Selector")?.Value ?? string.Empty)
            .ToArray();

        var views = new[]
        {
            File.ReadAllText(Path.Combine(raiz, "src", "Ace.Desktop", "Views", "SidebarView.axaml")),
            File.ReadAllText(Path.Combine(raiz, "src", "Ace.Desktop", "Views", "HeaderView.axaml")),
            File.ReadAllText(Path.Combine(raiz, "src", "Ace.Desktop", "Views", "RodapeConsoleView.axaml")),
        };

        var classesUsadas = views
            .SelectMany(xml => Regex.Matches(xml, @"ace-anim-[a-z0-9-]+").Select(m => m.Value))
            .Distinct(StringComparer.Ordinal)
            .ToArray();

        Assert.NotEmpty(classesUsadas);
        foreach (var classe in classesUsadas)
        {
            Assert.Contains(seletores, s => s.Contains($"Button.{classe}:pointerover", StringComparison.Ordinal));
        }
    }

    [Fact]
    public void AceIconAnimations_TodasAsAnimacoesDevemSerReacaoCurtaOneShot()
    {
        var caminho = Path.Combine(EncontrarRaizRepo(), "src", "Ace.Desktop", "Assets", "AceIconAnimations.axaml");
        var animDoc = XDocument.Load(caminho);
        var animacoes = animDoc.Descendants(AvaloniaNs + "Animation").ToArray();

        Assert.True(animacoes.Length >= 10, $"Esperadas ao menos 10 animações definidas, encontradas: {animacoes.Length}");
        foreach (var anim in animacoes)
        {
            Assert.Equal("1", anim.Attribute("IterationCount")?.Value);
            var duracao = TimeSpan.Parse(anim.Attribute("Duration")?.Value ?? "0:0:0");
            Assert.InRange(duracao.TotalMilliseconds, 250, 600);
        }

        // Regressao Avalonia 12: Animation nao possui animator direto para RenderTransform;
        // keyframes devem usar RotateTransform.Angle / ScaleTransform.* / TranslateTransform.* / Opacity.
        var propriedades = animDoc.Descendants(AvaloniaNs + "KeyFrame")
            .Descendants(AvaloniaNs + "Setter")
            .Select(s => s.Attribute("Property")?.Value ?? string.Empty)
            .ToArray();
        Assert.DoesNotContain("RenderTransform", propriedades);
    }
}
