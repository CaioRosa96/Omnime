using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Text.Json;
using System.Text.RegularExpressions;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Adapters.Integrations;

/// <summary>Gerencia envio e monitoramento de torrents via WebUI REST API v2 do qBittorrent.</summary>
public sealed class QBittorrentWebUiAdapter : IDownloaderPort, IDownloaderDiagnosticsPort, IDisposable
{
    private static readonly Regex ReBtih = new(
        @"(?:^|[?&])xt=urn:btih:([A-Za-z0-9]+)",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static readonly Regex ReHex40 = new("^[0-9a-fA-F]{40}$", RegexOptions.Compiled);

    private static readonly HashSet<string> EstadosSeedSeguros = new(StringComparer.Ordinal)
    {
        "uploading", "stalledUP", "queuedUP", "pausedUP", "stoppedUP", "forcedUP",
    };

    private readonly string _url;
    private readonly string _username;
    private readonly string _password;
    private readonly string _category;
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly bool _verificarPortaLocalTcp;
    private readonly Func<string, long> _obterTamanhoArquivoLocal;
    private readonly SemaphoreSlim _authLock = new(1, 1);
    private bool _autenticado;

    public QBittorrentWebUiAdapter(
        string url = "http://127.0.0.1:18080",
        string username = "ace",
        string password = "",
        string category = "ace",
        HttpClient? httpClient = null,
        TimeSpan? timeout = null,
        bool? verificarPortaLocalTcp = null,
        Func<string, long>? obterTamanhoArquivoLocal = null)
    {
        _url = (string.IsNullOrWhiteSpace(url) ? "http://127.0.0.1:18080" : url).Trim().TrimEnd('/');
        _username = username ?? string.Empty;
        _password = password ?? string.Empty;
        _category = string.IsNullOrWhiteSpace(category) ? "ace" : category.Trim();
        _ownsHttpClient = httpClient is null;
        _verificarPortaLocalTcp = verificarPortaLocalTcp ?? (httpClient is null);
        _obterTamanhoArquivoLocal = obterTamanhoArquivoLocal ?? ObterTamanhoDiscoReal;

        if (httpClient is not null)
        {
            _httpClient = httpClient;
        }
        else
        {
            var handler = new HttpClientHandler
            {
                UseCookies = true,
                CookieContainer = new CookieContainer(),
            };
            _httpClient = new HttpClient(handler)
            {
                Timeout = timeout ?? TimeSpan.FromSeconds(3),
            };
        }
    }

    /// <summary>Extrai e normaliza o infoHash SHA-1 hexadecimal (40 chars) de uma URI magnet (Hex ou Base32).</summary>
    public static string? ExtrairHashDeMagnet(string? magnetUrl)
    {
        if (string.IsNullOrWhiteSpace(magnetUrl))
        {
            return null;
        }
        var match = ReBtih.Match(magnetUrl.Trim());
        if (!match.Success)
        {
            return null;
        }
        var bruto = match.Groups[1].Value;
        if (ReHex40.IsMatch(bruto))
        {
            return bruto.ToLowerInvariant();
        }
        if (bruto.Length == 32)
        {
            var bytes = DecodeBase32(bruto);
            return bytes is { Length: 20 } ? Convert.ToHexStringLower(bytes) : null;
        }
        return null;
    }

    public async Task<DiagnosticoConexaoDownloader> DiagnosticarConexaoAsync(CancellationToken ct = default)
    {
        if (_verificarPortaLocalTcp && !await PortaLocalAcessivelAsync(_url, ct).ConfigureAwait(false))
        {
            _autenticado = false;
            return new DiagnosticoConexaoDownloader(
                false,
                StatusConexaoDownloader.OfflineRecusado,
                "qBittorrent fechado ou WebUI desativada na porta configurada.",
                UrlTestada: _url);
        }

        try
        {
            using var resp = await EnviarAutenticadoAsync(
                () => new HttpRequestMessage(HttpMethod.Get, $"{_url}/api/v2/app/version"),
                ct).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode)
            {
                var body = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
                return ClassificarStatusHttp(resp.StatusCode, body);
            }
            var versao = (await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false)).Trim();
            return new DiagnosticoConexaoDownloader(
                true,
                StatusConexaoDownloader.Conectado,
                "Conexão estabelecida com sucesso!",
                string.IsNullOrEmpty(versao) ? null : versao,
                _url);
        }
        catch (QBAuthException authExc)
        {
            return new DiagnosticoConexaoDownloader(
                false,
                authExc.Codigo,
                authExc.Message,
                UrlTestada: _url);
        }
        catch (Exception exc)
        {
            _autenticado = false;
            return ClassificarExcecao(exc);
        }
    }

    public async Task<bool> EstaOnlineAsync(CancellationToken ct = default) =>
        (await DiagnosticarConexaoAsync(ct).ConfigureAwait(false)).Ok;

    public async Task<bool> EncerrarAplicacaoAsync(CancellationToken ct = default)
    {
        try
        {
            using var resp = await EnviarAutenticadoAsync(
                () => new HttpRequestMessage(HttpMethod.Post, $"{_url}/api/v2/app/shutdown"),
                ct).ConfigureAwait(false);
            _autenticado = false;
            return resp.IsSuccessStatusCode;
        }
        catch
        {
            _autenticado = false;
            return false;
        }
    }

    public async Task<string?> AdicionarTorrentAsync(
        string magnetUrl,
        string? savePath = null,
        string? category = null,
        CancellationToken ct = default)
    {
        var torrentHash = ExtrairHashDeMagnet(magnetUrl);
        if (string.IsNullOrEmpty(torrentHash))
        {
            return null;
        }

        try
        {
            using var resp = await EnviarAutenticadoAsync(() =>
            {
                var campos = new List<KeyValuePair<string, string>>
                {
                    new("urls", magnetUrl),
                    new("category", string.IsNullOrWhiteSpace(category) ? _category : category),
                    new("tags", "ace"),
                };
                if (!string.IsNullOrWhiteSpace(savePath))
                {
                    campos.Add(new("savepath", savePath));
                    campos.Add(new("autoTMM", "false"));
                    campos.Add(new("useDownloadPath", "false"));
                }
                return new HttpRequestMessage(HttpMethod.Post, $"{_url}/api/v2/torrents/add")
                {
                    Content = new FormUrlEncodedContent(campos),
                };
            }, ct).ConfigureAwait(false);

            if (!resp.IsSuccessStatusCode)
            {
                return null;
            }
            var texto = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
            return texto.Contains("fail", StringComparison.OrdinalIgnoreCase) ? null : torrentHash;
        }
        catch
        {
            _autenticado = false;
            return null;
        }
    }

    public async Task<TorrentStatus?> ObterStatusTorrentAsync(string torrentHash, CancellationToken ct = default)
    {
        var hashNorm = (torrentHash ?? string.Empty).Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(hashNorm))
        {
            return null;
        }

        try
        {
            using var resp = await EnviarAutenticadoAsync(
                () => new HttpRequestMessage(HttpMethod.Get, $"{_url}/api/v2/torrents/info?hashes={Uri.EscapeDataString(hashNorm)}"),
                ct).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode)
            {
                return null;
            }

            var lista = ParsearListaTorrents(await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false), hashNorm);
            return lista.FirstOrDefault();
        }
        catch
        {
            _autenticado = false;
            return null;
        }
    }

    public async Task<IReadOnlyDictionary<string, TorrentStatus>> ObterStatusTorrentsEmLoteAsync(
        IEnumerable<string> torrentHashes,
        CancellationToken ct = default)
    {
        var unicos = torrentHashes
            .Select(h => (h ?? string.Empty).Trim().ToLowerInvariant())
            .Where(h => !string.IsNullOrEmpty(h))
            .Distinct(StringComparer.Ordinal)
            .ToArray();
        if (unicos.Length == 0)
        {
            return new Dictionary<string, TorrentStatus>();
        }

        try
        {
            var hashesParam = string.Join('|', unicos);
            using var resp = await EnviarAutenticadoAsync(
                () => new HttpRequestMessage(HttpMethod.Get, $"{_url}/api/v2/torrents/info?hashes={Uri.EscapeDataString(hashesParam)}"),
                ct).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode)
            {
                return new Dictionary<string, TorrentStatus>();
            }

            var lista = ParsearListaTorrents(await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false));
            return lista
                .Where(t => !string.IsNullOrEmpty(t.Hash))
                .ToDictionary(t => t.Hash, StringComparer.Ordinal);
        }
        catch
        {
            _autenticado = false;
            return new Dictionary<string, TorrentStatus>();
        }
    }

    public async Task<IReadOnlyList<TorrentFileEntry>> ListarArquivosTorrentAsync(
        string torrentHash,
        CancellationToken ct = default)
    {
        var status = await ObterStatusTorrentAsync(torrentHash, ct).ConfigureAwait(false);
        if (status is null)
        {
            return [];
        }

        try
        {
            using var resp = await EnviarAutenticadoAsync(
                () => new HttpRequestMessage(HttpMethod.Get, $"{_url}/api/v2/torrents/files?hash={Uri.EscapeDataString(status.Hash)}"),
                ct).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode)
            {
                return [];
            }

            using var doc = JsonDocument.Parse(await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false));
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
            {
                return [];
            }

            var resultado = new List<TorrentFileEntry>();
            var idxEnum = 0;
            foreach (var arq in doc.RootElement.EnumerateArray())
            {
                var rel = GetString(arq, "name");
                if (string.IsNullOrEmpty(rel))
                {
                    idxEnum++;
                    continue;
                }
                var full = !string.IsNullOrWhiteSpace(status.SavePath)
                    ? Path.GetFullPath(Path.Combine(status.SavePath, rel))
                    : Path.GetFullPath(rel);

                resultado.Add(new TorrentFileEntry(
                    index: GetInt(arq, "index", idxEnum),
                    relativePath: rel,
                    fullPath: full,
                    sizeBytes: GetLong(arq, "size", 0),
                    progress: GetDouble(arq, "progress", status.Progress),
                    priority: GetInt(arq, "priority", 1)));
                idxEnum++;
            }
            return resultado;
        }
        catch
        {
            _autenticado = false;
            return [];
        }
    }

    public async Task<bool> DefinirPrioridadeArquivosAsync(
        string torrentHash,
        IEnumerable<int> fileIds,
        int priority,
        CancellationToken ct = default)
    {
        var hashNorm = (torrentHash ?? string.Empty).Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(hashNorm))
        {
            return false;
        }
        var ids = fileIds.ToArray();
        if (ids.Length == 0)
        {
            return true;
        }

        try
        {
            using var resp = await EnviarAutenticadoAsync(() => new HttpRequestMessage(HttpMethod.Post, $"{_url}/api/v2/torrents/filePrio")
            {
                Content = new FormUrlEncodedContent(
                [
                    new("hash", hashNorm),
                    new("id", string.Join('|', ids.Select(i => i.ToString(CultureInfo.InvariantCulture)))),
                    new("priority", priority.ToString(CultureInfo.InvariantCulture)),
                ]),
            }, ct).ConfigureAwait(false);
            return resp.IsSuccessStatusCode;
        }
        catch
        {
            _autenticado = false;
            return false;
        }
    }

    public async Task<string?> ObterArquivoPrincipalAsync(string torrentHash, CancellationToken ct = default)
    {
        var status = await ObterStatusTorrentAsync(torrentHash, ct).ConfigureAwait(false);
        if (status is null)
        {
            return null;
        }
        var arquivos = await ListarArquivosTorrentAsync(status.Hash, ct).ConfigureAwait(false);
        var videos = arquivos.Where(a => BatchFileResolver.EhArquivoVideo(a.RelativePath)).ToList();
        if (videos.Count > 0)
        {
            return videos.MaxBy(v => v.SizeBytes)?.FullPath;
        }
        if (!string.IsNullOrWhiteSpace(status.ContentPath) && BatchFileResolver.EhArquivoVideo(status.ContentPath))
        {
            return Path.GetFullPath(status.ContentPath);
        }
        return null;
    }

    public async Task<string?> ObterArquivoEpisodioAsync(
        string torrentHash,
        double episodeNumber,
        int? seasonNumber = null,
        CancellationToken ct = default)
    {
        var status = await ObterStatusTorrentAsync(torrentHash, ct).ConfigureAwait(false);
        if (status is null)
        {
            return null;
        }

        var arquivos = await ListarArquivosTorrentAsync(status.Hash, ct).ConfigureAwait(false);
        if (arquivos.Count > 0)
        {
            return BatchFileResolver.ResolverArquivoEpisodio(arquivos, episodeNumber, seasonNumber)?.FullPath;
        }

        if (!string.IsNullOrWhiteSpace(status.ContentPath) && BatchFileResolver.EhArquivoVideo(status.ContentPath))
        {
            var caminhoUnico = Path.GetFullPath(status.ContentPath);
            var entryUnica = new TorrentFileEntry(
                index: 0,
                relativePath: Path.GetFileName(caminhoUnico),
                fullPath: caminhoUnico,
                sizeBytes: _obterTamanhoArquivoLocal(caminhoUnico),
                progress: status.Progress);
            return BatchFileResolver.ResolverArquivoEpisodio([entryUnica], episodeNumber, seasonNumber)?.FullPath;
        }
        return null;
    }

    public async Task<bool> EstaConcluidoParaProcessamentoAsync(
        string torrentHash,
        double? episodeNumber = null,
        CancellationToken ct = default)
    {
        var status = await ObterStatusTorrentAsync(torrentHash, ct).ConfigureAwait(false);
        if (status is null || !EstadosSeedSeguros.Contains(status.State))
        {
            return false;
        }

        if (episodeNumber.HasValue)
        {
            var arquivos = await ListarArquivosTorrentAsync(status.Hash, ct).ConfigureAwait(false);
            if (arquivos.Count > 0)
            {
                var entry = BatchFileResolver.ResolverArquivoEpisodio(arquivos, episodeNumber.Value);
                if (entry is null || entry.Priority <= 0 || entry.Progress < 1.0)
                {
                    return false;
                }
                return _obterTamanhoArquivoLocal(entry.FullPath) > 0;
            }
        }

        if (status.Progress < 1.0 || status.AmountLeft != 0)
        {
            return false;
        }

        var caminho = episodeNumber.HasValue
            ? await ObterArquivoEpisodioAsync(status.Hash, episodeNumber.Value, ct: ct).ConfigureAwait(false)
            : await ObterArquivoPrincipalAsync(status.Hash, ct).ConfigureAwait(false);
        return !string.IsNullOrWhiteSpace(caminho) && _obterTamanhoArquivoLocal(caminho) > 0;
    }

    public async Task<bool> MoverTorrentAsync(string torrentHash, string novoSavePath, CancellationToken ct = default)
    {
        var hashNorm = (torrentHash ?? string.Empty).Trim().ToLowerInvariant();
        var destino = (novoSavePath ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(hashNorm) || string.IsNullOrEmpty(destino))
        {
            return false;
        }
        try
        {
            using var resp = await EnviarAutenticadoAsync(() => new HttpRequestMessage(HttpMethod.Post, $"{_url}/api/v2/torrents/setLocation")
            {
                Content = new FormUrlEncodedContent([new("hashes", hashNorm), new("location", destino)]),
            }, ct).ConfigureAwait(false);
            return resp.IsSuccessStatusCode;
        }
        catch
        {
            _autenticado = false;
            return false;
        }
    }

    public async Task<bool> RemoverTorrentAsync(
        string torrentHash,
        bool apagarDados = false,
        CancellationToken ct = default)
    {
        var hashNorm = (torrentHash ?? string.Empty).Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(hashNorm))
        {
            return false;
        }
        try
        {
            using var resp = await EnviarAutenticadoAsync(() => new HttpRequestMessage(HttpMethod.Post, $"{_url}/api/v2/torrents/delete")
            {
                Content = new FormUrlEncodedContent(
                [
                    new("hashes", hashNorm),
                    new("deleteFiles", apagarDados ? "true" : "false"),
                ]),
            }, ct).ConfigureAwait(false);
            return resp.IsSuccessStatusCode;
        }
        catch
        {
            _autenticado = false;
            return false;
        }
    }

    private async Task<HttpResponseMessage> EnviarAutenticadoAsync(
        Func<HttpRequestMessage> requestFactory,
        CancellationToken ct)
    {
        if (!_autenticado)
        {
            await GarantirLoginAsync(ct).ConfigureAwait(false);
        }

        using var req1 = requestFactory();
        var resp = await _httpClient.SendAsync(req1, ct).ConfigureAwait(false);
        if (resp.StatusCode == HttpStatusCode.Forbidden)
        {
            resp.Dispose();
            _autenticado = false;
            await GarantirLoginAsync(ct).ConfigureAwait(false);
            using var req2 = requestFactory();
            resp = await _httpClient.SendAsync(req2, ct).ConfigureAwait(false);
        }
        return resp;
    }

    private async Task GarantirLoginAsync(CancellationToken ct)
    {
        await _authLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            if (_autenticado)
            {
                return;
            }
            using var loginReq = new HttpRequestMessage(HttpMethod.Post, $"{_url}/api/v2/auth/login")
            {
                Content = new FormUrlEncodedContent(
                [
                    new("username", _username),
                    new("password", _password),
                ]),
            };
            using var loginResp = await _httpClient.SendAsync(loginReq, ct).ConfigureAwait(false);
            var body = await loginResp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);

            if (loginResp.StatusCode == HttpStatusCode.Forbidden)
            {
                var banido = body.Contains("ban", StringComparison.OrdinalIgnoreCase)
                    || body.Contains("too many", StringComparison.OrdinalIgnoreCase);
                throw new QBAuthException(
                    banido ? StatusConexaoDownloader.IpBanido : StatusConexaoDownloader.AuthInvalida,
                    banido
                        ? "IP bloqueado temporariamente pelo qBittorrent após tentativas inválidas."
                        : "Usuário ou senha inválidos na WebUI do qBittorrent.");
            }
            if (loginResp.StatusCode == HttpStatusCode.Unauthorized
                || body.Trim().Equals("Fails.", StringComparison.OrdinalIgnoreCase))
            {
                throw new QBAuthException(
                    StatusConexaoDownloader.AuthInvalida,
                    "Usuário ou senha inválidos na WebUI do qBittorrent.");
            }
            if (!loginResp.IsSuccessStatusCode)
            {
                var diag = ClassificarStatusHttp(loginResp.StatusCode, body);
                throw new QBAuthException(diag.Codigo, diag.Mensagem);
            }
            _autenticado = true;
        }
        finally
        {
            _authLock.Release();
        }
    }

    private DiagnosticoConexaoDownloader ClassificarStatusHttp(HttpStatusCode status, string body)
    {
        if (status == HttpStatusCode.Forbidden
            && (body.Contains("ban", StringComparison.OrdinalIgnoreCase) || body.Contains("too many", StringComparison.OrdinalIgnoreCase)))
        {
            return new DiagnosticoConexaoDownloader(
                false, StatusConexaoDownloader.IpBanido,
                "IP bloqueado temporariamente pelo qBittorrent após tentativas inválidas.", UrlTestada: _url);
        }
        if (status is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden)
        {
            return new DiagnosticoConexaoDownloader(
                false, StatusConexaoDownloader.AuthInvalida,
                "Usuário ou senha inválidos na WebUI do qBittorrent.", UrlTestada: _url);
        }
        if (status == HttpStatusCode.NotFound || (int)status >= 400)
        {
            return new DiagnosticoConexaoDownloader(
                false, StatusConexaoDownloader.PortaOutroServico,
                "A porta configurada respondeu, mas não parece ser uma WebUI válida do qBittorrent.", UrlTestada: _url);
        }
        return new DiagnosticoConexaoDownloader(
            false, StatusConexaoDownloader.ErroDesconhecido,
            "Não foi possível conectar ao qBittorrent.", UrlTestada: _url);
    }

    private DiagnosticoConexaoDownloader ClassificarExcecao(Exception exc)
    {
        if (exc is TaskCanceledException or TimeoutException)
        {
            return new DiagnosticoConexaoDownloader(
                false, StatusConexaoDownloader.Timeout,
                "Tempo esgotado ao aguardar resposta da WebUI do qBittorrent.", UrlTestada: _url);
        }
        if (exc is HttpRequestException hre && hre.InnerException is SocketException)
        {
            return new DiagnosticoConexaoDownloader(
                false, StatusConexaoDownloader.OfflineRecusado,
                "qBittorrent fechado ou WebUI desativada na porta configurada.", UrlTestada: _url);
        }
        var msg = exc.Message.ToLowerInvariant();
        if (msg.Contains("refused") || msg.Contains("recusou") || exc is HttpRequestException)
        {
            return new DiagnosticoConexaoDownloader(
                false, StatusConexaoDownloader.OfflineRecusado,
                "qBittorrent fechado ou WebUI desativada na porta configurada.", UrlTestada: _url);
        }
        return new DiagnosticoConexaoDownloader(
            false, StatusConexaoDownloader.ErroDesconhecido,
            "Não foi possível conectar ao qBittorrent.", UrlTestada: _url);
    }

    private static List<TorrentStatus> ParsearListaTorrents(string json, string hashPadrao = "")
    {
        var lista = new List<TorrentStatus>();
        using var doc = JsonDocument.Parse(json);
        if (doc.RootElement.ValueKind != JsonValueKind.Array)
        {
            return lista;
        }
        foreach (var el in doc.RootElement.EnumerateArray())
        {
            lista.Add(new TorrentStatus(
                hash: GetString(el, "hash", hashPadrao).ToLowerInvariant(),
                name: GetString(el, "name"),
                state: GetString(el, "state"),
                progress: GetDouble(el, "progress", 0.0),
                savePath: GetString(el, "save_path"),
                contentPath: GetString(el, "content_path"),
                amountLeft: GetLong(el, "amount_left", 0)));
        }
        return lista;
    }

    private static async Task<bool> PortaLocalAcessivelAsync(string url, CancellationToken ct)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri))
        {
            return true;
        }
        var host = uri.Host.ToLowerInvariant();
        if (host is not ("127.0.0.1" or "localhost" or "::1"))
        {
            return true;
        }
        var porta = uri.Port > 0 ? uri.Port : (uri.Scheme == "https" ? 443 : 80);
        try
        {
            using var tcp = new TcpClient();
            using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeoutCts.CancelAfter(600);
            await tcp.ConnectAsync(host, porta, timeoutCts.Token).ConfigureAwait(false);
            return true;
        }
        catch
        {
            return false;
        }
    }

    private static long ObterTamanhoDiscoReal(string caminho) =>
        File.Exists(caminho) ? new FileInfo(caminho).Length : 0L;

    private static byte[]? DecodeBase32(string input)
    {
        const string alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
        var buffer = 0;
        var bitsLeft = 0;
        var output = new List<byte>();
        foreach (var ch in input.ToUpperInvariant())
        {
            var val = alphabet.IndexOf(ch);
            if (val < 0)
            {
                return null;
            }
            buffer = (buffer << 5) | val;
            bitsLeft += 5;
            if (bitsLeft >= 8)
            {
                bitsLeft -= 8;
                output.Add((byte)((buffer >> bitsLeft) & 0xFF));
            }
        }
        return [.. output];
    }

    private static string GetString(JsonElement el, string prop, string fallback = "") =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.String ? (v.GetString() ?? fallback) : fallback;

    private static int GetInt(JsonElement el, string prop, int fallback) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var i) ? i : fallback;

    private static long GetLong(JsonElement el, string prop, long fallback) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt64(out var l) ? l : fallback;

    private static double GetDouble(JsonElement el, string prop, double fallback) =>
        el.TryGetProperty(prop, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetDouble(out var d) ? d : fallback;

    public void Dispose()
    {
        _authLock.Dispose();
        if (_ownsHttpClient)
        {
            _httpClient.Dispose();
        }
    }

    private sealed class QBAuthException(StatusConexaoDownloader codigo, string message) : Exception(message)
    {
        public StatusConexaoDownloader Codigo { get; } = codigo;
    }
}
