using Avalonia;
using Avalonia.Media;

namespace Ace.Desktop.Views.Controls;

/// <summary>Recursos gráficos pré-alocados do <see cref="AceLogoControl"/> para renderização sem alocações por frame.</summary>
internal static class AceLogoPalette
{
    public static readonly Rect RetanguloBase = new(11, 11, 490, 490);
    public static readonly Rect RetanguloAnel = new(25, 25, 462, 462);
    public static readonly RoundedRect ClipSquircle = new(RetanguloBase, 108);

    public static readonly IBrush FundoSquircle = CriarGradienteAbsolutoY(
        11, 501,
        (0.0, Color.Parse("#27303C")),
        (0.55, Color.Parse("#171E27")),
        (1.0, Color.Parse("#10141B")));

    public static readonly IBrush ChamaExterna = CriarGradienteVertical(
        (0.0, Color.Parse("#36D4FA")),
        (0.45, Color.Parse("#2EA0F4")),
        (1.0, Color.Parse("#387AF1")));

    public static readonly IBrush FacetaLateral = new SolidColorBrush(Color.Parse("#3B7DF2"));

    public static readonly IBrush FacetaTopo = CriarGradienteVertical(
        (0.0, Color.Parse("#5CE4FF")),
        (1.0, Color.Parse("#30B8F5")));

    public static readonly IBrush ChamaCiano = CriarGradienteVertical(
        (0.0, Color.Parse("#34E4F8")),
        (1.0, Color.Parse("#1BC4E8")));

    public static readonly IBrush NucleoBranco = CriarGradienteVertical(
        (0.0, Color.Parse("#FFFFFF")),
        (0.75, Color.Parse("#E6F5FC")),
        (1.0, Color.Parse("#CDEAF8")));

    public static readonly IBrush CunhaInferior = new SolidColorBrush(Color.Parse("#34B4F4"));
    public static readonly IBrush FagulhaExterna = new SolidColorBrush(Color.Parse("#6EEBFF"));
    public static readonly IBrush FagulhaCentro = new SolidColorBrush(Color.Parse("#FFFFFF"));

    public static readonly IBrush HaloExterno = CriarGradienteRadial(
        Color.Parse("#CC28C2FF"),
        Color.Parse("#551D7AF2"),
        Color.Parse("#001D7AF2"));

    public static readonly IBrush HaloInterno = CriarGradienteRadial(
        Color.Parse("#EE9CF6FF"),
        Color.Parse("#4428D4FF"),
        Color.Parse("#0028D4FF"));

    public static readonly IPen PenAnelBase = new Pen(new SolidColorBrush(Color.Parse("#88435263")), 4.2);
    public static readonly IPen PenAnelBrilho = new Pen(new SolidColorBrush(Color.Parse("#6656D8FF")), 4.6);

    private static LinearGradientBrush CriarGradienteAbsolutoY(double y0, double y1, params (double Offset, Color Cor)[] paradas) =>
        new()
        {
            StartPoint = new RelativePoint(256, y0, RelativeUnit.Absolute),
            EndPoint = new RelativePoint(256, y1, RelativeUnit.Absolute),
            GradientStops = CriarParadas(paradas),
        };

    private static LinearGradientBrush CriarGradienteVertical(params (double Offset, Color Cor)[] paradas) =>
        new()
        {
            StartPoint = new RelativePoint(0.5, 0.0, RelativeUnit.Relative),
            EndPoint = new RelativePoint(0.5, 1.0, RelativeUnit.Relative),
            GradientStops = CriarParadas(paradas),
        };

    private static RadialGradientBrush CriarGradienteRadial(Color centro, Color meio, Color borda) =>
        new()
        {
            Center = new RelativePoint(0.5, 0.5, RelativeUnit.Relative),
            GradientOrigin = new RelativePoint(0.5, 0.5, RelativeUnit.Relative),
            RadiusX = new RelativeScalar(0.5, RelativeUnit.Relative),
            RadiusY = new RelativeScalar(0.5, RelativeUnit.Relative),
            GradientStops =
            [
                new GradientStop(centro, 0.0),
                new GradientStop(meio, 0.55),
                new GradientStop(borda, 1.0),
            ],
        };

    private static GradientStops CriarParadas((double Offset, Color Cor)[] paradas)
    {
        var stops = new GradientStops();
        foreach (var (offset, cor) in paradas)
        {
            stops.Add(new GradientStop(cor, offset));
        }

        return stops;
    }
}
