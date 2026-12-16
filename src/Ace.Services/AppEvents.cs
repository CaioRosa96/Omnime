using Ace.Domain;

namespace Ace.Services;

/// <summary>Evento base emitido pelo núcleo de orquestração para consumidores externos.</summary>
public abstract record AppEvent;

/// <summary>Evento de log estruturado emitido pelos serviços do ACE.</summary>
public sealed record LogEmitido(string Nivel, string Mensagem) : AppEvent;

/// <summary>Notifica alteração na lista de obras acompanhadas na Watchlist.</summary>
public sealed record WatchlistAlterada(int? AnilistId = null) : AppEvent;

/// <summary>Notifica mudança de estado ou progresso de um episódio.</summary>
public sealed record EpisodioAtualizado(TrackedEpisode Episodio) : AppEvent;

/// <summary>Notifica o resumo ao final de cada ciclo do scheduler.</summary>
public sealed record CicloConcluido(IReadOnlyDictionary<string, int> Resumo) : AppEvent;
