namespace Ace.Ports;

/// <summary>Resultado imutável da consulta de nova versão no GitHub Releases.</summary>
public sealed record ResultadoVerificacaoAtualizacao(
    string Alvo,
    string VersaoAtual,
    string VersaoDisponivel = "",
    bool Disponivel = false,
    bool PodeAutoAtualizar = false,
    string UrlRelease = "",
    string UrlDownload = "",
    string NomeAsset = "",
    string Sha256Esperado = "",
    string NotasResumo = "",
    string Erro = "",
    string CodigoErro = "",
    string ModoExecucao = "source");

/// <summary>Staging validado por SHA-256 e pronto para substituição atômica.</summary>
public sealed record PlanoAplicacaoAtualizacao(
    string VersaoDestino,
    string DiretorioApp,
    string DiretorioStaging,
    string DiretorioExtraido,
    string CaminhoZip,
    string Sha256Validado);

/// <summary>Contrato para verificação de versões e aplicação segura de atualizações.</summary>
public interface IUpdaterPort
{
    bool ExecutandoCompilado();

    Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoAceAsync(
        string versaoAtual,
        CancellationToken ct = default);

    Task<ResultadoVerificacaoAtualizacao> VerificarAtualizacaoTradutorAsync(
        CancellationToken ct = default);

    Task<PlanoAplicacaoAtualizacao> PrepararAtualizacaoAceAsync(
        ResultadoVerificacaoAtualizacao resultado,
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);

    bool AplicarAtualizacaoAce(PlanoAplicacaoAtualizacao plano);

    Task<string> AtualizarTradutorAsync(
        Action<double, string>? aoProgredir = null,
        CancellationToken ct = default);
}
