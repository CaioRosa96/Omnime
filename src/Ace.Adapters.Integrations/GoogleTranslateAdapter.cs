using System.Net;
using System.Text;
using System.Text.Json;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>Cliente HTTP resiliente para tradução de sinopses com retry exponencial e disjuntor.</summary>
public sealed class GoogleTranslateAdapter : ISynopsisTranslatorPort, IDisposable
{
    private const string EndpointPadrao = "https://translate.googleapis.com/translate_a/single";
    private const int TamanhoMaxBloco = 3500;

    private readonly string _endpointUrl;
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly int _maxRetries;
    private readonly int _limiarFalhas;
    private readonly TimeSpan _cooldown;
    private readonly Func<DateTimeOffset> _now;
    private readonly Func<TimeSpan, CancellationToken, Task> _delayAsync;
    private readonly Lock _disjuntorLock = new();
    private int _falhasConsecutivas;
    private DateTimeOffset _abertoAte = DateTimeOffset.MinValue;

    public GoogleTranslateAdapter(
        string endpointUrl = EndpointPadrao,
        HttpClient? httpClient = null,
        TimeSpan? timeout = null,
        int maxRetries = 3,
        int limiarFalhas = 3,
        TimeSpan? cooldown = null,
        Func<DateTimeOffset>? nowProvider = null,
        Func<TimeSpan, CancellationToken, Task>? delayAsync = null)
    {
        _endpointUrl = string.IsNullOrWhiteSpace(endpointUrl) ? EndpointPadrao : endpointUrl.Trim();
        _ownsHttpClient = httpClient is null;
        _httpClient = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(8) };
        _maxRetries = Math.Max(1, maxRetries);
        _limiarFalhas = Math.Max(1, limiarFalhas);
        _cooldown = cooldown is { TotalSeconds: >= 1 } ? cooldown.Value : TimeSpan.FromSeconds(120);
        _now = nowProvider ?? (() => DateTimeOffset.UtcNow);
        _delayAsync = delayAsync ?? Task.Delay;
    }

    public bool EstaDisponivel()
    {
        lock (_disjuntorLock)
        {
            return _now() >= _abertoAte;
        }
    }

    public async Task<string?> TraduzirTextoAsync(
        string texto,
        string idiomaDestino = "pt",
        CancellationToken ct = default)
    {
        var blocos = DividirEmBlocos(texto);
        if (blocos.Count == 0 || !EstaDisponivel())
        {
            return null;
        }

        var destino = NormalizarDestino(idiomaDestino);
        var traduzidos = new List<string>(blocos.Count);
        foreach (var bloco in blocos)
        {
            var trecho = await TraduzirBlocoAsync(bloco, destino, ct).ConfigureAwait(false);
            if (trecho is null)
            {
                return null;
            }
            traduzidos.Add(trecho);
        }

        var resultado = string.Join("\n\n", traduzidos).Trim();
        return string.IsNullOrEmpty(resultado) ? null : resultado;
    }

    public void Fechar() => Dispose();

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }

    public static IReadOnlyList<string> DividirEmBlocos(string? texto, int limite = TamanhoMaxBloco)
    {
        var limpo = (texto ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(limpo))
        {
            return [];
        }
        if (limpo.Length <= limite)
        {
            return [limpo];
        }

        var blocos = new List<string>();
        var restante = limpo;
        while (restante.Length > limite)
        {
            var corte = Math.Max(
                restante.LastIndexOf('\n', limite - 1),
                Math.Max(
                    restante.LastIndexOf(". ", limite - 1, StringComparison.Ordinal),
                    restante.LastIndexOf(' ', limite - 1)));
            corte = corte <= 0 ? limite : corte + 1;

            var parte = restante[..corte].Trim();
            if (!string.IsNullOrEmpty(parte))
            {
                blocos.Add(parte);
            }
            restante = restante[corte..].Trim();
        }
        if (!string.IsNullOrEmpty(restante))
        {
            blocos.Add(restante);
        }
        return blocos;
    }

    public static string? ExtrairTextoTraduzido(string jsonPayload)
    {
        try
        {
            using var doc = JsonDocument.Parse(jsonPayload);
            if (doc.RootElement.ValueKind != JsonValueKind.Array || doc.RootElement.GetArrayLength() == 0)
            {
                return null;
            }
            var sentencas = doc.RootElement[0];
            if (sentencas.ValueKind != JsonValueKind.Array)
            {
                return null;
            }

            var sb = new StringBuilder();
            foreach (var item in sentencas.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.Array
                    && item.GetArrayLength() > 0
                    && item[0].ValueKind == JsonValueKind.String)
                {
                    sb.Append(item[0].GetString());
                }
            }
            var resultado = sb.ToString().Trim();
            return string.IsNullOrEmpty(resultado) ? null : resultado;
        }
        catch
        {
            return null;
        }
    }

    private async Task<string?> TraduzirBlocoAsync(string bloco, string destino, CancellationToken ct)
    {
        for (var tentativa = 0; tentativa < _maxRetries; tentativa++)
        {
            if (!EstaDisponivel())
            {
                return null;
            }

            try
            {
                var url = $"{_endpointUrl}?client=gtx&sl=auto&tl={Uri.EscapeDataString(destino)}&dt=t&q={Uri.EscapeDataString(bloco)}";
                using var resp = await _httpClient.GetAsync(url, ct).ConfigureAwait(false);
                var status = (int)resp.StatusCode;

                if (status is 400 or 401 or 403 or 404)
                {
                    return null;
                }
                if (resp.StatusCode == HttpStatusCode.TooManyRequests)
                {
                    RegistrarFalha(abrirImediato: true);
                    return null;
                }
                if (status >= 500 || !resp.IsSuccessStatusCode)
                {
                    throw new HttpRequestException($"HTTP {status}");
                }

                var json = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
                var texto = ExtrairTextoTraduzido(json);
                if (texto is not null)
                {
                    RegistrarSucesso();
                }
                return texto;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                throw;
            }
            catch
            {
                RegistrarFalha(abrirImediato: false);
                if (tentativa + 1 >= _maxRetries || !EstaDisponivel())
                {
                    return null;
                }
                await _delayAsync(TimeSpan.FromMilliseconds(500 * Math.Pow(2, tentativa)), ct).ConfigureAwait(false);
            }
        }
        return null;
    }

    private void RegistrarSucesso()
    {
        lock (_disjuntorLock)
        {
            _falhasConsecutivas = 0;
            _abertoAte = DateTimeOffset.MinValue;
        }
    }

    private void RegistrarFalha(bool abrirImediato)
    {
        lock (_disjuntorLock)
        {
            if (abrirImediato)
            {
                _falhasConsecutivas = _limiarFalhas;
                _abertoAte = _now().Add(_cooldown);
                return;
            }
            _falhasConsecutivas++;
            if (_falhasConsecutivas >= _limiarFalhas)
            {
                _abertoAte = _now().Add(_cooldown);
            }
        }
    }

    private static string NormalizarDestino(string? idiomaDestino)
    {
        var limpo = (idiomaDestino ?? "pt").Trim().ToLowerInvariant();
        return limpo is "pt-br" or "pt_br" or "por" or "" ? "pt" : limpo;
    }
}
