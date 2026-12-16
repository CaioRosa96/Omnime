namespace Ace.Adapters.Tests;

/// <summary>Handler HTTP determinístico em memória para testar adaptadores sem acesso à rede.</summary>
internal sealed class StubHttpMessageHandler : HttpMessageHandler
{
    private readonly Func<HttpRequestMessage, int, Task<HttpResponseMessage>> _responder;
    private int _callCount;

    public List<(HttpMethod Method, string Url, string? Body)> Requests { get; } = [];

    public StubHttpMessageHandler(Func<HttpRequestMessage, int, Task<HttpResponseMessage>> responder)
    {
        _responder = responder;
    }

    public StubHttpMessageHandler(Func<HttpRequestMessage, int, HttpResponseMessage> syncResponder)
        : this((req, idx) => Task.FromResult(syncResponder(req, idx)))
    {
    }

    protected override async Task<HttpResponseMessage> SendAsync(
        HttpRequestMessage request,
        CancellationToken cancellationToken)
    {
        var idx = Interlocked.Increment(ref _callCount);
        var body = request.Content is not null
            ? await request.Content.ReadAsStringAsync(cancellationToken).ConfigureAwait(false)
            : null;
        Requests.Add((request.Method, request.RequestUri?.ToString() ?? string.Empty, body));
        return await _responder(request, idx).ConfigureAwait(false);
    }
}
