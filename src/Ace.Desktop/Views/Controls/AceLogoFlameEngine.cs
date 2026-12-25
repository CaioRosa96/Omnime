namespace Ace.Desktop.Views.Controls;

/// <summary>
/// Motor determinístico de física de fogo para a logo do ACE.
/// Mantém o estado estático 100% fiel ao ícone original quando <see cref="Heat"/> é zero
/// e anima labaredas, brilho térmico e fagulhas exclusivamente durante a interação.
/// </summary>
public sealed class AceLogoFlameEngine
{
    public const double AncoraBaseY = 355.0;
    public const double TetoSegurancaY = 34.0;
    private const double AlturaChama = 278.0;
    private const double VelocidadeAquecimento = 5.6;
    private const double VelocidadeResfriamento = 2.5;
    private const double MaxDeltaSegundos = 0.05;

    private struct EstadoFagulha
    {
        public double Idade;
        public PerfilFagulha Perfil;
        public bool Ativa;
    }

    private readonly EstadoFagulha[] _fagulhas = new EstadoFagulha[AceLogoGeometry.PerfisFagulhas.Length];
    private readonly List<FagulhaFogo> _fagulhasVisiveis = new(AceLogoGeometry.PerfisFagulhas.Length);

    public AceLogoFlameEngine()
    {
        for (var i = 0; i < _fagulhas.Length; i++)
        {
            _fagulhas[i] = new EstadoFagulha
            {
                Idade = -i * 0.14,
                Perfil = AceLogoGeometry.PerfisFagulhas[i],
                Ativa = false,
            };
        }
    }

    /// <summary>Intensidade atual da chama entre 0 (repouso exato) e 1 (hover pleno).</summary>
    public double Heat { get; private set; }

    /// <summary>Tempo acumulado de animação em segundos.</summary>
    public double TempoSegundos { get; private set; }

    /// <summary>Pulso térmico rápido (0..1) usado para tremulação do brilho e do núcleo.</summary>
    public double PulsoBrilho { get; private set; }

    /// <summary>Indica se ainda há transição ou fagulha ativa exigindo próximo frame.</summary>
    public bool Ativo => Heat > 0.001 || _fagulhasVisiveis.Count > 0;

    /// <summary>Fagulhas visíveis no frame corrente.</summary>
    public IReadOnlyList<FagulhaFogo> FagulhasVisiveis => _fagulhasVisiveis;

    /// <summary>Avança a simulação em <paramref name="dtSegundos"/> e retorna se o loop deve continuar.</summary>
    public bool Avancar(double dtSegundos, bool ponteiroSobre)
    {
        var dt = Math.Clamp(dtSegundos, 0.0, MaxDeltaSegundos);
        Heat = ponteiroSobre
            ? Math.Min(1.0, Heat + (dt * VelocidadeAquecimento))
            : Math.Max(0.0, Heat - (dt * VelocidadeResfriamento));

        if (Heat > 0.001 || _fagulhasVisiveis.Count > 0)
        {
            TempoSegundos += dt;
        }

        PulsoBrilho = Heat <= 0.001
            ? 0.0
            : Math.Clamp(
                0.55 + (0.30 * Math.Sin(TempoSegundos * 15.0)) + (0.15 * Math.Cos(TempoSegundos * 23.5)),
                0.0,
                1.0);

        AtualizarFagulhas(dt, ponteiroSobre);

        if (!ponteiroSobre && !Ativo)
        {
            Heat = 0.0;
            PulsoBrilho = 0.0;
            return false;
        }

        return ponteiroSobre || Ativo;
    }

    /// <summary>Reinicia imediatamente para o estado estático de repouso.</summary>
    public void Resetar()
    {
        Heat = 0.0;
        PulsoBrilho = 0.0;
        _fagulhasVisiveis.Clear();
        for (var i = 0; i < _fagulhas.Length; i++)
        {
            _fagulhas[i].Ativa = false;
            _fagulhas[i].Idade = -i * 0.14;
        }
    }

    /// <summary>Aplica ondulação orgânica de fogo a um vértice mantendo a base ancorada.</summary>
    public Ponto2D DeformarPonto(Ponto2D ponto, double fatorCamada, double defasagemFase)
    {
        if (Heat <= 0.0001 || fatorCamada <= 0.0)
        {
            return ponto;
        }

        var alturaNormalizada = Math.Clamp((AncoraBaseY - ponto.Y) / AlturaChama, 0.0, 1.0);
        if (alturaNormalizada <= 0.0)
        {
            return ponto;
        }

        var peso = Math.Pow(alturaNormalizada, 1.42) * Heat * fatorCamada;
        var faseX = (ponto.X - 256.0) * 0.022;
        var t = TempoSegundos;

        var swayX = (
            (Math.Sin((t * 8.2) - (ponto.Y * 0.024) + faseX + defasagemFase) * 12.0)
            + (Math.Sin((t * 14.9) + (ponto.Y * 0.036) - (faseX * 1.3)) * 5.2)) * peso;

        var flickerY = (
            -10.5
            + (Math.Sin((t * 11.8) + (faseX * 1.5) + defasagemFase) * 12.5)
            + (Math.Cos((t * 19.3) - (ponto.Y * 0.030)) * 5.0)) * peso;

        return new Ponto2D(ponto.X + swayX, Math.Max(TetoSegurancaY, ponto.Y + flickerY));
    }

    private void AtualizarFagulhas(double dt, bool emitirNovas)
    {
        _fagulhasVisiveis.Clear();
        var podeEmitir = emitirNovas && Heat >= 0.25;

        for (var i = 0; i < _fagulhas.Length; i++)
        {
            ref var f = ref _fagulhas[i];
            if (!AvancarCicloFagulha(ref f, dt, podeEmitir, i))
            {
                continue;
            }

            var p = f.Perfil;
            var progresso = Math.Clamp(f.Idade / p.Duracao, 0.0, 1.0);
            var y = p.Y - (p.VelocidadeY * f.Idade);
            if (y < TetoSegurancaY) { continue; }

            var x = p.X + (Math.Sin((TempoSegundos * 9.5) + p.Fase + (progresso * 4.0)) * p.AmplitudeX);
            var envelope = progresso < 0.2 ? progresso / 0.2 : 1.0 - ((progresso - 0.2) / 0.8);
            var opacidade = Math.Clamp(envelope * Math.Max(Heat, 0.35), 0.0, 0.95);
            var raio = p.Raio * (1.0 - (0.55 * progresso));

            if (opacidade > 0.02 && raio > 0.4)
            {
                _fagulhasVisiveis.Add(new FagulhaFogo(x, y, raio, opacidade));
            }
        }
    }

    private static bool AvancarCicloFagulha(ref EstadoFagulha f, double dt, bool podeEmitir, int indice)
    {
        if (!f.Ativa)
        {
            if (!podeEmitir) { return false; }
            f.Idade += dt;
            if (f.Idade < 0.0) { return false; }
            f.Ativa = true;
            f.Idade = 0.0;
            return true;
        }

        f.Idade += dt;
        if (f.Idade < f.Perfil.Duracao)
        {
            return true;
        }

        if (podeEmitir)
        {
            f.Idade -= f.Perfil.Duracao;
            return true;
        }

        f.Ativa = false;
        f.Idade = -indice * 0.10;
        return false;
    }
}
