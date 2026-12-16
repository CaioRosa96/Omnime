using Ace.Domain;
using Ace.Ports;

namespace Ace.Presentation.ViewModels;

/// <summary>ViewModel Zero-GUI para diagnóstico de disco, limpeza segura de sobras e migração da Biblioteca.</summary>
public sealed class ArmazenamentoViewModel : ViewModelBase
{
    private readonly IAppControllerPort _controller;
    private DiagnosticoArmazenamentoDisco _diagnostico = new();
    private ResultadoMigracaoBiblioteca? _ultimaAvaliacao;
    private string _destinoMigracao = string.Empty;
    private string _statusMensagem = "Clique em Atualizar Diagnóstico para medir o uso real de disco.";
    private bool _ocupado;

    public ArmazenamentoViewModel(IAppControllerPort controller)
    {
        _controller = controller ?? throw new ArgumentNullException(nameof(controller));
    }

    public DiagnosticoArmazenamentoDisco Diagnostico
    {
        get => _diagnostico;
        private set
        {
            if (SetField(ref _diagnostico, value))
            {
                RaisePropertyChanged(nameof(EspacoBibliotecaTexto));
                RaisePropertyChanged(nameof(EspacoDownloadsTexto));
                RaisePropertyChanged(nameof(EspacoLivreTexto));
                RaisePropertyChanged(nameof(SobrasTexto));
                RaisePropertyChanged(nameof(SobrasTempTexto));
                RaisePropertyChanged(nameof(OrfaosBibliotecaTexto));
                RaisePropertyChanged(nameof(PossuiTempLegado));
                RaisePropertyChanged(nameof(HardlinksTexto));
            }
        }
    }

    public ResultadoMigracaoBiblioteca? UltimaAvaliacao
    {
        get => _ultimaAvaliacao;
        private set => SetField(ref _ultimaAvaliacao, value);
    }

    public string DestinoMigracao
    {
        get => _destinoMigracao;
        set => SetField(ref _destinoMigracao, value);
    }

    public string StatusMensagem
    {
        get => _statusMensagem;
        set => SetField(ref _statusMensagem, value);
    }

    public bool Ocupado
    {
        get => _ocupado;
        private set => SetField(ref _ocupado, value);
    }

    public string EspacoBibliotecaTexto => $"Biblioteca: {Formatadores.FormatarTamanhoBytes(Diagnostico.BytesBiblioteca)}";
    public string EspacoDownloadsTexto => $"Downloads temporários: {Formatadores.FormatarTamanhoBytes(Diagnostico.BytesDownloads)}";
    public string EspacoLivreTexto => $"Livre no volume: {Formatadores.FormatarTamanhoBytes(Diagnostico.BytesLivresVolume)}";
    public string HardlinksTexto => $"Compartilhado por hardlink: {Formatadores.FormatarTamanhoBytes(Diagnostico.BytesHardlinksCompartilhados)}";
    public string SobrasTempTexto => (Diagnostico.QuantidadeOrfaosTemp + Diagnostico.QuantidadeSobrasTempAssistidos) > 0
        ? $"{Diagnostico.QuantidadeOrfaosTemp + Diagnostico.QuantidadeSobrasTempAssistidos} item(ns) ({Formatadores.FormatarTamanhoBytes(Diagnostico.BytesOrfaosTemp + Diagnostico.BytesSobrasTempAssistidos)})"
        : "0 B";
    public string OrfaosBibliotecaTexto => Diagnostico.QuantidadeOrfaosBiblioteca > 0
        ? $"{Diagnostico.QuantidadeOrfaosBiblioteca} arquivo(s) ({Formatadores.FormatarTamanhoBytes(Diagnostico.BytesOrfaosBiblioteca)})"
        : "0 B";
    public bool PossuiTempLegado => Diagnostico.PossuiTempLegado;
    public string SobrasTexto => Diagnostico.QtdSobras > 0 || Diagnostico.QtdTorrentsOrfaos > 0
        ? $"{Diagnostico.QtdSobras} arquivo(s) ({Formatadores.FormatarTamanhoBytes(Diagnostico.BytesSobras)}) e {Diagnostico.QtdTorrentsOrfaos} torrent(s) órfão(s)"
        : "Nenhuma sobra órfã detectada.";

    public async Task AtualizarDiagnosticoAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            Diagnostico = await _controller.InspecionarArmazenamentoAsync(ct).ConfigureAwait(false);
            StatusMensagem = $"Diagnóstico atualizado ({SobrasTexto}).";
        }
        finally
        {
            Ocupado = false;
        }
    }

    public ResultadoMigracaoBiblioteca AvaliarMigracao(string? destino = null)
    {
        var alvo = string.IsNullOrWhiteSpace(destino) ? DestinoMigracao : destino.Trim();
        DestinoMigracao = alvo;
        var res = _controller.AvaliarMigracaoBiblioteca(alvo);
        UltimaAvaliacao = res;
        StatusMensagem = res.Message;
        return res;
    }

    public async Task<ResultadoMigracaoBiblioteca> ExecutarMigracaoAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var res = await _controller.MigrarBibliotecaAsync(DestinoMigracao, ct).ConfigureAwait(false);
            UltimaAvaliacao = res;
            StatusMensagem = res.Message;
            Diagnostico = await _controller.InspecionarArmazenamentoAsync(ct).ConfigureAwait(false);
            return res;
        }
        finally
        {
            Ocupado = false;
        }
    }

    public Task<ResultadoLimpezaSobrasDisco> LimparSobrasAsync(
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default)
        => LimparSobrasAsync(true, false, removerTorrentsOrfaos, ct);

    public async Task<ResultadoLimpezaSobrasDisco> LimparSobrasAsync(
        bool incluirSobrasTemp,
        bool incluirOrfaosBiblioteca,
        bool removerTorrentsOrfaos = true,
        CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var res = await _controller.LimparSobrasDiscoAsync(
                incluirSobrasTemp, incluirOrfaosBiblioteca, removerTorrentsOrfaos, ct).ConfigureAwait(false);
            StatusMensagem = string.IsNullOrWhiteSpace(res.Mensagem)
                ? $"Limpeza concluída: {res.ArquivosRemovidos} arquivo(s), {res.TorrentsRemovidos} torrent(s), {Formatadores.FormatarTamanhoBytes(res.BytesLiberados)} liberado(s)."
                : res.Mensagem;
            Diagnostico = await _controller.InspecionarArmazenamentoAsync(ct).ConfigureAwait(false);
            return res;
        }
        finally
        {
            Ocupado = false;
        }
    }

    public async Task<ResultadoMigracaoBiblioteca> MigrarTempLegadoAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var res = await _controller.MigrarTempDownloadsLegadoAsync(ct).ConfigureAwait(false);
            StatusMensagem = res.Message;
            Diagnostico = await _controller.InspecionarArmazenamentoAsync(ct).ConfigureAwait(false);
            return res;
        }
        finally
        {
            Ocupado = false;
        }
    }

    public async Task<ResultadoOtimizacaoBiblioteca> OtimizarHardlinksAsync(CancellationToken ct = default)
    {
        Ocupado = true;
        try
        {
            var res = await _controller.OtimizarHardlinksAsync(ct).ConfigureAwait(false);
            StatusMensagem = string.IsNullOrWhiteSpace(res.Mensagem)
                ? $"Hardlinks otimizados: {res.HardlinksCriados} criado(s)."
                : res.Mensagem;
            Diagnostico = await _controller.InspecionarArmazenamentoAsync(ct).ConfigureAwait(false);
            return res;
        }
        finally
        {
            Ocupado = false;
        }
    }

    public bool AbrirPastaBiblioteca() => _controller.AbrirPastaBiblioteca(null);
}
