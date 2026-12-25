namespace Ace.Desktop.Views.Controls;

/// <summary>Ponto bidimensional no espaço vetorial 512x512 da logo do ACE.</summary>
public readonly record struct Ponto2D(double X, double Y);

/// <summary>Estado visual de uma fagulha emitida pelas pontas da labareda durante o hover.</summary>
public readonly record struct FagulhaFogo(double X, double Y, double Raio, double Opacidade);

/// <summary>Perfil determinístico de nascimento e trajetória de uma fagulha.</summary>
internal readonly record struct PerfilFagulha(
    double X,
    double Y,
    double Duracao,
    double VelocidadeY,
    double AmplitudeX,
    double Fase,
    double Raio);

/// <summary>Polígonos vetoriais normalizados (512x512) fieis à identidade visual do ACE.</summary>
public static class AceLogoGeometry
{
    public const double TamanhoCanvas = 512.0;

    public static readonly Ponto2D[] ChamaExternaBase =
    [
        new(161, 389), new(122, 300), new(156, 224), new(160, 176), new(191, 217),
        new(237, 144), new(231, 77),  new(302, 144), new(314, 192), new(321, 238),
        new(337, 221), new(342, 179), new(358, 221), new(390, 300), new(351, 389),
        new(256, 435),
    ];

    public static readonly Ponto2D[] FacetaLateralEsquerdaBase =
    [
        new(161, 389), new(122, 300), new(156, 224), new(169, 253), new(149, 301),
    ];

    public static readonly Ponto2D[] FacetaLateralDireitaBase =
    [
        new(351, 389), new(390, 300), new(358, 221), new(343, 253), new(363, 301),
    ];

    public static readonly Ponto2D[] FacetaTopoBase =
    [
        new(231, 77), new(302, 144), new(314, 192), new(288, 165), new(256, 118),
    ];

    public static readonly Ponto2D[] ChamaCianoBase =
    [
        new(161, 389), new(149, 301), new(169, 253), new(196, 280),
        new(256, 170), new(316, 280), new(343, 253), new(363, 301), new(351, 389),
        new(256, 435),
    ];

    public static readonly Ponto2D[] NucleoBrancoBase =
    [
        new(179, 360), new(170, 299), new(170, 255), new(196, 281),
        new(256, 172), new(316, 281), new(342, 255), new(342, 299), new(333, 360),
        new(256, 435),
    ];

    public static readonly Ponto2D[] CunhaInferiorEsquerdaBase =
    [
        new(195, 404), new(226, 387), new(256, 435),
    ];

    public static readonly Ponto2D[] CunhaInferiorDireitaBase =
    [
        new(322, 400), new(300, 364), new(256, 435),
    ];

    public static readonly Ponto2D[] RecorteABase =
    [
        new(256, 226), new(220, 287), new(280, 323), new(210, 364),
        new(236, 319), new(211, 304), new(152, 396), new(193, 411),
        new(289, 347), new(324, 407), new(358, 393),
    ];

    internal static readonly PerfilFagulha[] PerfisFagulhas =
    [
        new(236, 94,  0.85, 86, 11, 0.2, 5.2),
        new(274, 134, 0.95, 92, 13, 1.7, 4.4),
        new(164, 186, 0.80, 78, 10, 3.1, 4.0),
        new(344, 188, 0.88, 82, 10, 4.4, 4.2),
        new(252, 118, 0.72, 98, 12, 5.3, 3.8),
        new(216, 152, 0.90, 80,  9, 2.5, 3.5),
    ];
}
