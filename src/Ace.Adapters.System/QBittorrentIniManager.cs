using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace Ace.Adapters.System;

/// <summary>Leitura e atualização atômica linha-a-linha de qBittorrent.ini preservando formato Qt.</summary>
public static class QBittorrentIniManager
{
    public static string ObterCaminhoIniPerfil(string profileDir) =>
        Path.Combine(Path.GetFullPath(profileDir), "qBittorrent", "config", "qBittorrent.ini");

    public static List<string> LerLinhasIniQt(string caminhoIni)
    {
        if (!File.Exists(caminhoIni))
        {
            return [];
        }
        try
        {
            var texto = File.ReadAllText(caminhoIni, Encoding.UTF8);
            if (!texto.Contains('\0'))
            {
                return [.. texto.Split(["\r\n", "\n"], StringSplitOptions.None)];
            }
            var latin = File.ReadAllText(caminhoIni, Encoding.Latin1);
            return [.. latin.Split(["\r\n", "\n"], StringSplitOptions.None)];
        }
        catch
        {
            return [];
        }
    }

    public static string? LerValorChaveIni(IReadOnlyList<string> linhas, string secao, string chave)
    {
        var secaoAlvo = $"[{secao.Trim().ToLowerInvariant()}]";
        var chaveAlvo = chave.Trim().ToLowerInvariant();
        var emSecao = false;

        foreach (var linha in linhas)
        {
            var limpa = linha.Trim();
            if (limpa.StartsWith('[') && limpa.EndsWith(']'))
            {
                emSecao = string.Equals(limpa, secaoAlvo, StringComparison.OrdinalIgnoreCase);
                continue;
            }
            if (emSecao && limpa.Contains('=') && !limpa.StartsWith(';') && !limpa.StartsWith('#'))
            {
                var idx = limpa.IndexOf('=');
                var k = limpa[..idx].Trim();
                if (string.Equals(k, chaveAlvo, StringComparison.OrdinalIgnoreCase))
                {
                    return limpa[(idx + 1)..].Trim();
                }
            }
        }
        return null;
    }

    /// <summary>Atualiza o qBittorrent.ini do perfil isolado de forma idempotente e atômica.</summary>
    public static string GarantirConfiguracaoIni(
        string profileDir,
        int portaWebUi,
        string usuario,
        string hashPbkdf2,
        int? portaBt = null)
    {
        var caminhoIni = ObterCaminhoIniPerfil(profileDir);
        var pastaCfg = Path.GetDirectoryName(caminhoIni);
        if (!string.IsNullOrEmpty(pastaCfg))
        {
            Directory.CreateDirectory(pastaCfg);
        }

        var linhas = LerLinhasIniQt(caminhoIni);
        var portaBtResolvida = portaBt ?? (49152 + RandomNumberGenerator.GetInt32(16384));

        var obrigatorias = new Dictionary<string, Dictionary<string, string>>(StringComparer.OrdinalIgnoreCase)
        {
            ["Application"] = new(StringComparer.OrdinalIgnoreCase)
            {
                ["CheckForUpdates"] = "false",
            },
            ["LegalNotice"] = new(StringComparer.OrdinalIgnoreCase)
            {
                ["Accepted"] = "true",
            },
            ["Preferences"] = new(StringComparer.OrdinalIgnoreCase)
            {
                [@"General\StartMinimized"] = "true",
                [@"General\Systray"] = "true",
                [@"General\MinimizeToTray"] = "true",
                [@"General\NoSplashScreen"] = "true",
                [@"General\CloseToTray"] = "true",
                [@"WebUI\Enabled"] = "true",
                [@"WebUI\Address"] = "127.0.0.1",
                [@"WebUI\Port"] = portaWebUi.ToString(CultureInfo.InvariantCulture),
                [@"WebUI\UseUPnP"] = "false",
                [@"WebUI\Username"] = string.IsNullOrWhiteSpace(usuario) ? "ace" : usuario.Trim(),
                [@"WebUI\Password_PBKDF2"] = hashPbkdf2,
                [@"WebUI\LocalHostAuth"] = "true",
            },
        };

        var somenteSeAusente = new Dictionary<string, Dictionary<string, string>>(StringComparer.OrdinalIgnoreCase)
        {
            ["BitTorrent"] = new(StringComparer.OrdinalIgnoreCase)
            {
                [@"Session\Port"] = portaBtResolvida.ToString(CultureInfo.InvariantCulture),
            },
        };

        var novasLinhas = AtualizarLinhasPorSecao(linhas, obrigatorias, somenteSeAusente);
        var conteudo = string.Join('\n', novasLinhas).TrimEnd('\r', '\n') + '\n';
        var tmp = $"{caminhoIni}.tmp";
        File.WriteAllText(tmp, conteudo, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
        File.Move(tmp, caminhoIni, overwrite: true);
        return caminhoIni;
    }

    private static string FormatarValorIniQt(string valor)
    {
        if (valor.StartsWith("@ByteArray(", StringComparison.Ordinal)
            && !(valor.StartsWith('"') && valor.EndsWith('"')))
        {
            return $"\"{valor}\"";
        }
        return valor;
    }

    private static List<string> AtualizarLinhasPorSecao(
        IReadOnlyList<string> linhasExistentes,
        Dictionary<string, Dictionary<string, string>> obrigatorias,
        Dictionary<string, Dictionary<string, string>> somenteSeAusente)
    {
        var todasSecoes = new HashSet<string>(obrigatorias.Keys.Concat(somenteSeAusente.Keys), StringComparer.OrdinalIgnoreCase);
        var secoesVistas = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var gravadasPorSecao = todasSecoes.ToDictionary(
            s => s,
            _ => new HashSet<string>(StringComparer.OrdinalIgnoreCase),
            StringComparer.OrdinalIgnoreCase);

        string? secaoAtual = null;
        var saida = new List<string>();

        foreach (var linha in linhasExistentes)
        {
            var limpa = linha.Trim();
            if (limpa.StartsWith('[') && limpa.EndsWith(']'))
            {
                if (secaoAtual is not null && todasSecoes.Contains(secaoAtual))
                {
                    EmitirChavesFaltantes(secaoAtual, obrigatorias, somenteSeAusente, gravadasPorSecao[secaoAtual], saida);
                }
                secaoAtual = limpa[1..^1].Trim();
                secoesVistas.Add(secaoAtual);
                saida.Add(linha);
                continue;
            }

            if (secaoAtual is not null
                && todasSecoes.Contains(secaoAtual)
                && limpa.Contains('=')
                && !limpa.StartsWith(';')
                && !limpa.StartsWith('#'))
            {
                saida.Add(ReescreverLinhaChave(linha, limpa, secaoAtual, obrigatorias, somenteSeAusente, gravadasPorSecao[secaoAtual]));
                continue;
            }
            saida.Add(linha);
        }

        if (secaoAtual is not null && todasSecoes.Contains(secaoAtual))
        {
            EmitirChavesFaltantes(secaoAtual, obrigatorias, somenteSeAusente, gravadasPorSecao[secaoAtual], saida);
        }

        foreach (var sec in todasSecoes.Where(s => !secoesVistas.Contains(s)).OrderBy(s => s, StringComparer.OrdinalIgnoreCase))
        {
            if (saida.Count > 0 && !string.IsNullOrWhiteSpace(saida[^1]))
            {
                saida.Add(string.Empty);
            }
            saida.Add($"[{sec}]");
            EmitirChavesFaltantes(sec, obrigatorias, somenteSeAusente, gravadasPorSecao[sec], saida);
        }

        return saida;
    }

    private static string ReescreverLinhaChave(
        string linha,
        string limpa,
        string secaoAtual,
        Dictionary<string, Dictionary<string, string>> obrigatorias,
        Dictionary<string, Dictionary<string, string>> somenteSeAusente,
        HashSet<string> gravadas)
    {
        var idx = limpa.IndexOf('=');
        var chave = limpa[..idx].Trim();
        if (obrigatorias.TryGetValue(secaoAtual, out var obMap))
        {
            foreach (var kv in obMap)
            {
                if (string.Equals(kv.Key, chave, StringComparison.OrdinalIgnoreCase))
                {
                    gravadas.Add(kv.Key);
                    return $"{kv.Key}={FormatarValorIniQt(kv.Value)}";
                }
            }
        }
        if (somenteSeAusente.TryGetValue(secaoAtual, out var ausMap) && ausMap.ContainsKey(chave))
        {
            gravadas.Add(chave);
        }
        return linha;
    }

    private static void EmitirChavesFaltantes(
        string secao,
        Dictionary<string, Dictionary<string, string>> obrigatorias,
        Dictionary<string, Dictionary<string, string>> somenteSeAusente,
        HashSet<string> gravadas,
        List<string> saida)
    {
        if (obrigatorias.TryGetValue(secao, out var obMap))
        {
            foreach (var kv in obMap)
            {
                if (gravadas.Add(kv.Key))
                {
                    saida.Add($"{kv.Key}={FormatarValorIniQt(kv.Value)}");
                }
            }
        }
        if (somenteSeAusente.TryGetValue(secao, out var ausMap))
        {
            foreach (var kv in ausMap)
            {
                if (gravadas.Add(kv.Key))
                {
                    saida.Add($"{kv.Key}={FormatarValorIniQt(kv.Value)}");
                }
            }
        }
    }
}
