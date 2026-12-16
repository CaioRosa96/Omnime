using System.Text;
using System.Text.RegularExpressions;
using Ace.Domain;

namespace Ace.Presentation;

/// <summary>Formata o relatório técnico do sistema ocultando credenciais, tokens e chaves de API.</summary>
public static class DiagnosticFormatter
{
    private static readonly string[] TermosSensiveis =
        ["password", "senha", "token", "api_key", "apikey", "secret"];

    private static readonly Regex ReCredencialUrl = new(
        @"(https?://)([^:@/\s]+):([^@/\s]+)@",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    public static bool EhChaveSensivel(string? chave)
    {
        var low = (chave ?? string.Empty).ToLowerInvariant();
        return TermosSensiveis.Any(t => low.Contains(t, StringComparison.Ordinal));
    }

    public static string SanitizarValor(string? valor)
    {
        if (string.IsNullOrWhiteSpace(valor))
        {
            return "--";
        }
        return ReCredencialUrl.Replace(valor.Trim(), "$1***:***@");
    }

    public static string FormatarRelatorio(DiagnosticoAmbienteDto dados)
    {
        var sb = new StringBuilder();
        sb.AppendLine("=== APLICACAO ===");
        sb.AppendLine($"Versao           : {dados.VersaoApp}");
        sb.AppendLine($"Runtime          : {dados.Runtime}");
        sb.AppendLine($"Sistema          : {dados.SistemaOperacional}");
        var nivelLog = dados.Caminhos.TryGetValue("NivelLog", out var nv) && !string.IsNullOrWhiteSpace(nv)
            ? nv
            : (dados.DevMode ? "DEBUG" : "INFO");
        sb.AppendLine($"Modo Desenv.     : {(dados.DevMode ? "ATIVO" : "INATIVO")}");
        sb.AppendLine($"Nivel de Log     : {nivelLog}");

        var st = dados.StatusSistema;
        sb.AppendLine();
        sb.AppendLine("=== INTEGRACOES ===");
        sb.AppendLine($"qBittorrent      : {(st.QbittorrentOnline ? "ONLINE" : "OFFLINE")} (modo={st.ModoQb}, gerenciado={(st.QbProcessoGerenciado ? "SIM" : "NAO")})");
        sb.AppendLine($"TradutorLegendas : {(st.TradutorDisponivel ? "DISPONIVEL" : "AUSENTE")}");
        sb.AppendLine($"MKVToolNix       : {(st.MkvtoolnixDisponivel ? "DISPONIVEL" : "AUSENTE")}");
        sb.AppendLine($"Player MPC-HC    : {(st.MpchcDisponivel ? "DISPONIVEL" : "AUSENTE")}");
        sb.AppendLine($"Scheduler        : {(st.SchedulerAtivo ? "ATIVO" : "PAUSADO")}");

        sb.AppendLine();
        sb.AppendLine("=== BANCO DE DADOS E CACHE ===");
        sb.AppendLine($"Obras seguidas   : {dados.TotalObras}");
        sb.AppendLine($"Total episodios  : {dados.TotalEpisodios}");
        if (dados.EpisodiosPorStatus.Count > 0)
        {
            var detalhes = string.Join(", ", dados.EpisodiosPorStatus
                .OrderBy(kv => kv.Key, StringComparer.Ordinal)
                .Select(kv => $"{kv.Key}={kv.Value}"));
            sb.AppendLine($"Por status       : {detalhes}");
        }
        sb.AppendLine($"Arquivo SQLite   : {(dados.BancoExiste ? "Presente" : "Ausente")} ({Formatadores.FormatarTamanhoBytes(dados.BancoBytes)})");
        sb.AppendLine($"Capas em disco   : {dados.CapasArquivos} arquivo(s) ({Formatadores.FormatarTamanhoBytes(dados.CapasBytes)})");

        if (dados.Caminhos.Count > 0)
        {
            sb.AppendLine();
            sb.AppendLine("=== CAMINHOS RESOLVIDOS ===");
            foreach (var (chave, valor) in dados.Caminhos.OrderBy(kv => kv.Key, StringComparer.Ordinal))
            {
                if (EhChaveSensivel(chave))
                {
                    continue;
                }
                sb.AppendLine($"{chave,-18}: {SanitizarValor(valor)}");
            }
        }

        return sb.ToString().TrimEnd();
    }
}
