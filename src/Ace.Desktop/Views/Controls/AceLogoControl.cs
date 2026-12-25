using Avalonia;
using Avalonia.Automation.Peers;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Media;
using Avalonia.Rendering;

namespace Ace.Desktop.Views.Controls;

/// <summary>
/// Controle vetorial da identidade visual do ACE com animação procedural de fogo
/// na labareda ao passar o mouse (0% de CPU em repouso, 60 fps via compositor em hover).
/// </summary>
public sealed class AceLogoControl : Control, ICustomHitTest
{
    public static readonly StyledProperty<bool> AnimacaoAtivaProperty =
        AvaloniaProperty.Register<AceLogoControl, bool>(nameof(AnimacaoAtiva), defaultValue: true);

    private readonly AceLogoFlameEngine _engine = new();
    private bool _ponteiroSobre;
    private bool _frameAgendado;
    private TimeSpan? _ultimoFrame;

    public AceLogoControl()
    {
        ClipToBounds = true;
    }

    public bool AnimacaoAtiva
    {
        get => GetValue(AnimacaoAtivaProperty);
        set => SetValue(AnimacaoAtivaProperty, value);
    }

    public bool HitTest(Point point) => new Rect(Bounds.Size).Contains(point);

    protected override AutomationPeer OnCreateAutomationPeer() => new ControlAutomationPeer(this);

    protected override void OnPointerEntered(PointerEventArgs e)
    {
        base.OnPointerEntered(e);
        _ponteiroSobre = true;
        if (AnimacaoAtiva)
        {
            GarantirProximoFrame();
        }
    }

    protected override void OnPointerExited(PointerEventArgs e)
    {
        base.OnPointerExited(e);
        _ponteiroSobre = false;
        if (_engine.Ativo)
        {
            GarantirProximoFrame();
        }
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnDetachedFromVisualTree(e);
        _ponteiroSobre = false;
        _frameAgendado = false;
        _ultimoFrame = null;
        _engine.Resetar();
    }

    public override void Render(DrawingContext context)
    {
        var largura = Bounds.Width;
        var altura = Bounds.Height;
        if (largura <= 0 || altura <= 0)
        {
            return;
        }

        var escala = Math.Min(largura, altura) / AceLogoGeometry.TamanhoCanvas;
        var offsetX = (largura - (AceLogoGeometry.TamanhoCanvas * escala)) * 0.5;
        var offsetY = (altura - (AceLogoGeometry.TamanhoCanvas * escala)) * 0.5;
        var matriz = Matrix.CreateScale(escala, escala) * Matrix.CreateTranslation(offsetX, offsetY);

        using (context.PushTransform(matriz))
        {
            context.DrawRectangle(AceLogoPalette.FundoSquircle, null, AceLogoPalette.RetanguloBase, 108, 108);

            using (context.PushClip(AceLogoPalette.ClipSquircle))
            {
                DesenharHalosTermicos(context);
                DesenharCamadasChama(context);
                DesenharFagulhas(context);
            }

            context.DrawRectangle(null, AceLogoPalette.PenAnelBase, AceLogoPalette.RetanguloAnel, 95, 95);
            if (_engine.Heat > 0.01)
            {
                var opacidadeAnel = Math.Clamp(_engine.Heat * (0.45 + (0.25 * _engine.PulsoBrilho)), 0.0, 0.85);
                using (context.PushOpacity(opacidadeAnel))
                {
                    context.DrawRectangle(null, AceLogoPalette.PenAnelBrilho, AceLogoPalette.RetanguloAnel, 95, 95);
                }
            }
        }
    }

    private void DesenharHalosTermicos(DrawingContext context)
    {
        if (_engine.Heat <= 0.01)
        {
            return;
        }

        var pulso = _engine.PulsoBrilho;
        var raioExterno = 175.0 + (22.0 * pulso);
        var centroY = 248.0 - (14.0 * _engine.Heat);

        using (context.PushOpacity(Math.Clamp(_engine.Heat * (0.46 + (0.18 * pulso)), 0.0, 0.72)))
        {
            context.DrawEllipse(AceLogoPalette.HaloExterno, null, new Point(256, centroY), raioExterno, raioExterno * 1.12);
        }

        var raioInterno = 96.0 + (16.0 * pulso);
        using (context.PushOpacity(Math.Clamp(_engine.Heat * (0.30 + (0.20 * pulso)), 0.0, 0.58)))
        {
            context.DrawEllipse(AceLogoPalette.HaloInterno, null, new Point(256, 206 - (10 * pulso)), raioInterno, raioInterno * 1.25);
        }
    }

    private void DesenharCamadasChama(DrawingContext context)
    {
        DesenharPoligono(context, AceLogoGeometry.ChamaExternaBase, AceLogoPalette.ChamaExterna, 1.0, 0.0);
        DesenharPoligono(context, AceLogoGeometry.FacetaLateralEsquerdaBase, AceLogoPalette.FacetaLateral, 0.85, 0.18);
        DesenharPoligono(context, AceLogoGeometry.FacetaLateralDireitaBase, AceLogoPalette.FacetaLateral, 0.85, -0.18);
        DesenharPoligono(context, AceLogoGeometry.FacetaTopoBase, AceLogoPalette.FacetaTopo, 1.0, 0.0);
        DesenharPoligono(context, AceLogoGeometry.ChamaCianoBase, AceLogoPalette.ChamaCiano, 0.72, -0.35);
        DesenharPoligono(context, AceLogoGeometry.NucleoBrancoBase, AceLogoPalette.NucleoBranco, 0.45, -0.65);

        if (_engine.Heat > 0.05)
        {
            var brilhoNucleo = Math.Clamp(_engine.Heat * (0.16 + (0.18 * _engine.PulsoBrilho)), 0.0, 0.40);
            using (context.PushOpacity(brilhoNucleo))
            {
                DesenharPoligono(context, AceLogoGeometry.NucleoBrancoBase, AceLogoPalette.FagulhaCentro, 0.45, -0.65);
            }
        }

        DesenharPoligono(context, AceLogoGeometry.CunhaInferiorEsquerdaBase, AceLogoPalette.CunhaInferior, 0.0, 0.0);
        DesenharPoligono(context, AceLogoGeometry.CunhaInferiorDireitaBase, AceLogoPalette.CunhaInferior, 0.0, 0.0);
        DesenharPoligono(context, AceLogoGeometry.RecorteABase, AceLogoPalette.FundoSquircle, 0.0, 0.0);
    }

    private void DesenharFagulhas(DrawingContext context)
    {
        var fagulhas = _engine.FagulhasVisiveis;
        for (var i = 0; i < fagulhas.Count; i++)
        {
            var f = fagulhas[i];
            using (context.PushOpacity(f.Opacidade))
            {
                var centro = new Point(f.X, f.Y);
                context.DrawEllipse(AceLogoPalette.FagulhaExterna, null, centro, f.Raio * 1.45, f.Raio * 1.75);
                context.DrawEllipse(AceLogoPalette.FagulhaCentro, null, centro, f.Raio * 0.75, f.Raio * 0.95);
            }
        }
    }

    private void DesenharPoligono(
        DrawingContext context,
        Ponto2D[] pontosBase,
        IBrush brush,
        double fatorCamada,
        double defasagemFase)
    {
        var geometria = new StreamGeometry();
        using (var ctx = geometria.Open())
        {
            var p0 = _engine.DeformarPonto(pontosBase[0], fatorCamada, defasagemFase);
            ctx.BeginFigure(new Point(p0.X, p0.Y), isFilled: true);
            for (var i = 1; i < pontosBase.Length; i++)
            {
                var pi = _engine.DeformarPonto(pontosBase[i], fatorCamada, defasagemFase);
                ctx.LineTo(new Point(pi.X, pi.Y));
            }
            ctx.EndFigure(isClosed: true);
        }

        context.DrawGeometry(brush, null, geometria);
    }

    private void GarantirProximoFrame()
    {
        if (_frameAgendado)
        {
            return;
        }

        var topLevel = TopLevel.GetTopLevel(this);
        if (topLevel is null)
        {
            return;
        }

        _frameAgendado = true;
        topLevel.RequestAnimationFrame(OnAnimationFrame);
    }

    private void OnAnimationFrame(TimeSpan timestamp)
    {
        _frameAgendado = false;

        var dt = _ultimoFrame.HasValue
            ? (timestamp - _ultimoFrame.Value).TotalSeconds
            : (1.0 / 60.0);
        _ultimoFrame = timestamp;

        var continuar = _engine.Avancar(dt, _ponteiroSobre && AnimacaoAtiva);
        InvalidateVisual();

        if (continuar)
        {
            GarantirProximoFrame();
        }
        else
        {
            _ultimoFrame = null;
        }
    }
}
