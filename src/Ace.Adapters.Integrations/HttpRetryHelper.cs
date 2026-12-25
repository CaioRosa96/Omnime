using System.Net;

namespace Ace.Adapters.Integrations;

/// <summary>Helper interno para requisições HTTP com retry exponencial e respeito a erros permanentes.</summary>
internal static class HttpRetryHelper
{
    public static async Task<HttpResponseMessage?> SendWithRetryAsync(
        HttpClient client,
        Func<HttpRequestMessage> requestFactory,
        int maxRetries = 3,
        Func<TimeSpan, CancellationToken, Task>? delayAsync = null,
        CancellationToken ct = default)
    {
        var tentativas = Math.Max(1, maxRetries);
        var delay = delayAsync ?? Task.Delay;

        for (var i = 0; i < tentativas; i++)
        {
            ct.ThrowIfCancellationRequested();
            try
            {
                using var req = requestFactory();
                var resp = await client.SendAsync(req, ct).ConfigureAwait(false);
                var status = (int)resp.StatusCode;

                if (status is 400 or 401 or 403 or 404)
                {
                    resp.Dispose();
                    return null;
                }

                if (resp.StatusCode == HttpStatusCode.TooManyRequests || status >= 500)
                {
                    resp.Dispose();
                    if (i + 1 >= tentativas)
                    {
                        return null;
                    }
                    await delay(TimeSpan.FromMilliseconds(500 * Math.Pow(2, i)), ct).ConfigureAwait(false);
                    continue;
                }

                if (!resp.IsSuccessStatusCode)
                {
                    resp.Dispose();
                    return null;
                }

                return resp;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                throw;
            }
            catch (Exception exc) when (exc is HttpRequestException or TaskCanceledException)
            {
                if (i + 1 >= tentativas)
                {
                    return null;
                }
                await delay(TimeSpan.FromMilliseconds(500 * Math.Pow(2, i)), ct).ConfigureAwait(false);
            }
        }
        return null;
    }
}
