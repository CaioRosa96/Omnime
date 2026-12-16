namespace Ace.Presentation;

/// <summary>Dimensões iniciais calculadas em unidades lógicas para a janela principal.</summary>
public sealed record JanelaGeometriaDto(
    int Largura,
    int Altura,
    int PosicaoX,
    int PosicaoY,
    int LarguraMinima,
    int AlturaMinima);

/// <summary>Cálculos puros (Zero-GUI) de geometria responsiva da janela principal.</summary>
public static class GeometriaHelper
{
    public static JanelaGeometriaDto CalcularGeometriaJanelaPrincipal(
        int larguraTela,
        int alturaTela,
        double escala = 1.0)
    {
        var escalaSegura = Math.Max(0.5, double.IsNaN(escala) || escala <= 0 ? 1.0 : escala);
        var lw = Math.Max(640.0, larguraTela / escalaSegura);
        var lh = Math.Max(480.0, alturaTela / escalaSegura);
        var altura = (int)Math.Min(760, Math.Max(540, lh - 96));
        var largura = (int)Math.Min(1260, Math.Max(920, lw - 48));
        var posX = Math.Max(0, (int)Math.Floor((lw - largura) / 2.0));
        var posY = Math.Max(0, (int)Math.Floor((lh - 96 - altura) / 2.0));
        var minW = Math.Min(920, largura);
        var minH = Math.Min(540, altura);
        return new JanelaGeometriaDto(largura, altura, posX, posY, minW, minH);
    }
}
