"""Prototipo desktop standalone do Omnime usando MockControladorApp."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import replace

from omnime import __version__
from omnime.presentation.contracts import (
    TOOL_MPCHC,
    TOOL_QBITTORRENT,
    AnimeSeasonCardDTO,
    AppConfigDTO,
    BatchReconciliationResultDTO,
    CacheCleanupResultDTO,
    DiagnosticoSistemaDTO,
    DiskStorageSummaryDTO,
    EpisodeViewDTO,
    InterfaceGraficaPort,
    LibraryMigrationResultDTO,
    LibraryOptimizationResultDTO,
    OrphanCleanupResultDTO,
    ReleaseCandidateDTO,
    SearchProfileDTO,
    SystemStatusDTO,
    ToolActionResultDTO,
    TrackedAnimeDTO,
    UpdateInfoDTO,
    WatchedCleanupResultDTO,
)


def _criar_dados_iniciais() -> tuple[list[AnimeSeasonCardDTO], list[TrackedAnimeDTO]]:
    season_cards = [
        AnimeSeasonCardDTO(
            anilist_id=139587, canonical_title="Tensei Shitara Ken Deshita",
            subtitle_romaji="Reincarnated as a Sword", studio="C2C", weekday_index=2,
            airing_time_local="11:30", next_episode_number=6, total_episodes=12,
            cover_local_path=None, is_tracked=True,
            synopsis_short="Aventura de Fran e da espada inteligente em mundo de fantasia.",
        ),
        AnimeSeasonCardDTO(
            anilist_id=154587, canonical_title="Sousou no Frieren",
            subtitle_romaji="Frieren: Beyond Journey's End", studio="Madhouse", weekday_index=4,
            airing_time_local="12:00", next_episode_number=14, total_episodes=28,
            cover_local_path=None, is_tracked=False,
            synopsis_short="Jornada contemplativa apos a derrota do Rei Demonio.",
        ),
    ]
    eps = (
        EpisodeViewDTO(
            episode_id="139587:ep04", anilist_id=139587, episode_number=4.0, title="Episodio 04",
            airing_at_local_str="Qua 05/11 11:30", status="ASSISTIDO", download_progress=1.0,
            playback_position_ms=1380000, duration_ms=1420000, is_watched=True,
            processed_file_path="Biblioteca\\TenKen\\Ep04_PT-BR.mkv",
        ),
        EpisodeViewDTO(
            episode_id="139587:ep05", anilist_id=139587, episode_number=5.0, title="Episodio 05",
            airing_at_local_str="Qua 12/11 11:30", status="EM_ANDAMENTO", download_progress=1.0,
            playback_position_ms=702000, duration_ms=1420000, is_watched=False,
            processed_file_path="Biblioteca\\TenKen\\Ep05_PT-BR.mkv",
        ),
        EpisodeViewDTO(
            episode_id="139587:ep06", anilist_id=139587, episode_number=6.0, title="Episodio 06",
            airing_at_local_str="Qua 19/11 11:30", status="TRADUZINDO", download_progress=1.0,
        ),
    )
    watchlist = [
        TrackedAnimeDTO(
            anilist_id=139587, canonical_title="Tensei Shitara Ken Deshita",
            cover_local_path=None, total_episodes=12, profile=SearchProfileDTO(), episodes=eps,
        )
    ]
    return season_cards, watchlist


class MockControladorApp:
    """Simula o Back-end para validar a interface PySide6 isoladamente."""

    def __init__(self, view: InterfaceGraficaPort) -> None:
        self._view = view
        self._view.set_controller(self)
        self._scheduler_ativo = True
        self._recolhidos: set[int] = set()
        self._config = AppConfigDTO(
            library_dir="Biblioteca",
            tradutor_exe_path="bin\\TradutorLegendas\\TradutorLegendas.exe",
            mpchc_exe_path="C:\\Program Files\\MPC-HC\\mpc-hc64.exe",
            qb_url="http://127.0.0.1:8080",
            qb_username="admin",
            qb_password="",
            qb_modo="avancado",
        )
        self._season_cards, self._watchlist = _criar_dados_iniciais()

    def load_initial_data(self) -> None:
        self._view.set_dev_mode(self._config.dev_mode)
        self._view.apply_shortcuts(self._config.shortcuts)
        self._view.log("[MOCK] Carregando temporada e watchlist simulada...")
        self._view.render_season_schedule(self._season_cards)
        self._view.render_watchlist(self._watchlist)
        self.refresh_system_status()

    def sync_season(
        self, season: str | None = None, year: int | None = None, forcar_rede: bool = True
    ) -> None:
        self._view.log(
            f"[MOCK] Sincronizando temporada {season or 'atual'} {year or ''} (rede={forcar_rede})..."
        )
        self._view.update_progress(1, 1, "Grade sincronizada")
        self._view.render_season_schedule(self._season_cards)

    def add_to_watchlist(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        alvo = next((c for c in self._season_cards if c.anilist_id == anilist_id), None)
        if alvo is not None and not any(w.anilist_id == anilist_id for w in self._watchlist):
            self._season_cards = [
                replace(c, is_tracked=True) if c.anilist_id == anilist_id else c for c in self._season_cards
            ]
            ep_inicial = EpisodeViewDTO(
                episode_id=f"{anilist_id}:ep01", anilist_id=anilist_id, episode_number=1.0,
                title="Episodio 01", airing_at_local_str="Sex 12:00", status="PRONTO",
                download_progress=1.0, processed_file_path=f"{self._config.library_dir}\\Ep01.mkv",
            )
            self._watchlist.append(
                TrackedAnimeDTO(
                    anilist_id=alvo.anilist_id, canonical_title=alvo.canonical_title,
                    cover_local_path=alvo.cover_local_path, total_episodes=alvo.total_episodes,
                    profile=profile, episodes=(ep_inicial,),
                )
            )
            self._view.render_season_schedule(self._season_cards)
            self._view.render_watchlist(self._watchlist)
        self._view.log(f"[MOCK] Anime {anilist_id} adicionado a Watchlist ({profile.resolution}).")

    def update_search_profile(self, anilist_id: int, profile: SearchProfileDTO) -> None:
        self._watchlist = [replace(a, profile=profile) if a.anilist_id == anilist_id else a for a in self._watchlist]
        self._view.render_watchlist(self._watchlist)
        self._view.log(f"[MOCK] Perfil de busca do anime {anilist_id} atualizado.")

    def remove_from_watchlist(self, anilist_id: int) -> None:
        self._watchlist = [a for a in self._watchlist if a.anilist_id != anilist_id]
        self._season_cards = [
            replace(c, is_tracked=False) if c.anilist_id == anilist_id else c for c in self._season_cards
        ]
        self._view.render_season_schedule(self._season_cards)
        self._view.render_watchlist(self._watchlist)
        self._view.log(f"[MOCK] Anime {anilist_id} removido da Watchlist.")

    def trigger_episode_search(self, episode_id: str, forcar_futuro: bool = False) -> None:
        prefixo = "[MOCK][DEV]" if forcar_futuro else "[MOCK]"
        self._view.log(f"{prefixo} Busca manual disparada para {episode_id} (forcar_futuro={forcar_futuro}).")

    def resetar_erro_episodio(self, episode_id: str) -> None:
        self._atualizar_episodio_local(episode_id, error_message=None, retry_count=0)
        self._view.log(f"[MOCK][DEV] Erro resetado para {episode_id}.")

    def force_episode_translation(self, episode_id: str) -> None:
        self._atualizar_episodio_local(episode_id, status="PRONTO", error_message=None)
        self._view.log(f"[MOCK] Retraducao forcada executada para {episode_id}.")

    def trigger_scheduler_cycle(self) -> None:
        self._view.log("[MOCK] Ciclo manual do scheduler executado.")
        self._view.update_progress(1, 1, "Ciclo concluido sem pendencias.")

    def toggle_scheduler(self, enabled: bool) -> None:
        self._scheduler_ativo = enabled
        self._view.log(f"[MOCK] Scheduler {'retomado' if enabled else 'pausado'}.")
        self.refresh_system_status()

    def play_episode(self, episode_id: str, from_beginning: bool = False) -> None:
        inicio = "00:00" if from_beginning else "ponto salvo"
        self._view.log(f"[MOCK] Abrindo {episode_id} no MPC-HC a partir de {inicio}...")

        def _simular_reproducao() -> None:
            time.sleep(1.5)
            self._atualizar_episodio_local(
                episode_id, status="ASSISTIDO", playback_position_ms=1320000, duration_ms=1420000, is_watched=True
            )
            self._view.log(f"[MOCK] Episodio {episode_id} atingiu 92% e foi marcado como ASSISTIDO.")

        threading.Thread(target=_simular_reproducao, daemon=True).start()

    def _atualizar_episodio_local(self, episode_id: str, **alteracoes) -> None:
        ep_atualizado: EpisodeViewDTO | None = None
        for idx, anime in enumerate(self._watchlist):
            if any(ep.episode_id == episode_id for ep in anime.episodes):
                novos_eps = []
                for ep in anime.episodes:
                    if ep.episode_id == episode_id:
                        ep_atualizado = replace(ep, **alteracoes)
                        novos_eps.append(ep_atualizado)
                    else:
                        novos_eps.append(ep)
                self._watchlist[idx] = replace(anime, episodes=tuple(novos_eps))
                break
        if ep_atualizado is not None:
            self._view.update_episode_card(ep_atualizado)

    def toggle_episode_watched(self, episode_id: str, watched: bool) -> None:
        self._atualizar_episodio_local(episode_id, is_watched=watched, status="ASSISTIDO" if watched else "PRONTO")
        self._view.log(f"[MOCK] Episodio {episode_id} -> assistido={watched}.")

    def concluir_episodio(self, episode_id: str, excluir_video: bool = False, sempre_excluir: bool = False) -> None:
        if sempre_excluir:
            self._config = replace(self._config, auto_delete_watched_video=True)
        alteracoes: dict[str, object] = {"is_watched": True, "status": "ASSISTIDO"}
        if excluir_video:
            alteracoes["processed_file_path"] = None
        self._atualizar_episodio_local(episode_id, **alteracoes)
        self._view.log(f"[MOCK] Concluir episodio {episode_id} (excluir={excluir_video}, sempre={sempre_excluir}).")

    def open_episode_folder(self, episode_id: str) -> None:
        self._view.log(f"[MOCK] Abrindo pasta do episodio {episode_id}.")

    def save_settings(self, config: AppConfigDTO) -> None:
        anterior = self._config.library_dir
        self._config = config
        self._view.set_dev_mode(bool(getattr(config, "dev_mode", False)))
        self._view.apply_shortcuts(config.shortcuts)
        self._view.log(f"[MOCK] Configuracoes salvas (Biblioteca: {config.library_dir}).")
        if anterior != config.library_dir:
            self._view.show_library_migration_notice(
                LibraryMigrationResultDTO(
                    success=True,
                    has_enough_space=True,
                    old_library_dir=anterior,
                    new_library_dir=config.library_dir,
                    moved_files_count=0,
                    required_bytes=0,
                    available_bytes=1024 * 1024 * 1024,
                    temp_downloads_dir=f"{config.library_dir}\\_temp_downloads",
                    message=f"Pasta da Biblioteca atualizada para '{config.library_dir}'.",
                )
            )

    def get_current_settings(self) -> AppConfigDTO:
        return self._config

    def refresh_system_status(self) -> None:
        self._view.update_system_status(
            SystemStatusDTO(
                qbittorrent_online=True, tradutor_disponivel=True,
                mpchc_disponivel=True, scheduler_ativo=self._scheduler_ativo,
            )
        )

    def testar_conexao_qbittorrent(
        self,
        url: str,
        usuario: str,
        senha: str,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        _ = (usuario, senha)
        ok = bool(str(url or "").strip())
        msg = (
            "Conexão simulada estabelecida com sucesso!"
            if ok
            else "Informe a URL do qBittorrent WebUI."
        )
        if callable(ao_concluir):
            self._view.dispatch(lambda: ao_concluir(ok, msg))

    def preparar_qbittorrent_gerenciado(
        self, ao_concluir: Callable[[bool, str], None] | None = None
    ) -> None:
        self._view.log("[MOCK] Perfil isolado do qBittorrent preparado e conectado (simulado).")
        if callable(ao_concluir):
            self._view.dispatch(lambda: ao_concluir(True, "Conexão simulada estabelecida com sucesso!"))

    def preparar_todos_servicos(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        if callable(ao_progredir):
            self._view.dispatch(lambda: ao_progredir(1.0, "Todos os serviços configurados (simulado)."))
        if callable(ao_concluir):
            self._view.dispatch(lambda: ao_concluir(True, "Tudo pronto para começar!"))

    def dispensar_onboarding(self) -> None:
        self._config = replace(self._config, onboarding_dispensado=True)
        self._view.log("[MOCK] Faixa de boas-vindas ocultada.")

    def detectar_ferramenta(
        self, tipo: str, ao_concluir: Callable[[ToolActionResultDTO], None] | None = None
    ) -> None:
        if tipo == TOOL_MPCHC:
            caminho = self._config.mpchc_exe_path
        elif tipo == TOOL_QBITTORRENT:
            caminho = self._config.qb_exe_path or "C:\\Program Files\\qBittorrent\\qbittorrent.exe"
        else:
            caminho = self._config.tradutor_exe_path
        if callable(ao_concluir):
            ao_concluir(
                ToolActionResultDTO(sucesso=bool(caminho), caminho=caminho, mensagem="Detectado (simulado)")
            )

    def salvar_tema(self, tema: str) -> None:
        self._view.log(f"[MOCK] Tema salvo: {tema}")

    def registrar_caminho_ferramenta(
        self, tipo: str, caminho: str, python_path: str | None = None
    ) -> None:
        if tipo == TOOL_MPCHC:
            self._config = replace(self._config, mpchc_exe_path=caminho)
        elif tipo == TOOL_QBITTORRENT:
            self._config = replace(self._config, qb_exe_path=caminho)
        else:
            self._config = replace(
                self._config,
                tradutor_exe_path=caminho,
                tradutor_python_path=python_path if python_path is not None else self._config.tradutor_python_path,
            )

    def abrir_url_externa(self, url: str) -> None:
        self._view.log(f"[MOCK] URL externa: {url}")

    def otimizar_hardlinks_biblioteca(
        self, ao_concluir: Callable[[LibraryOptimizationResultDTO], None] | None = None
    ) -> None:
        dto = LibraryOptimizationResultDTO(mensagem="Otimizacao concluida (simulada).")
        if callable(ao_concluir):
            ao_concluir(dto)

    def migrar_temp_downloads_legado(
        self, ao_concluir: Callable[[LibraryMigrationResultDTO], None] | None = None
    ) -> None:
        dto = LibraryMigrationResultDTO(
            True, True, "", "", 0, 0, 0, "", "Nenhuma pasta temporaria antiga encontrada."
        )
        if callable(ao_concluir):
            ao_concluir(dto)

    def inspecionar_armazenamento_disco(
        self, ao_concluir: Callable[[DiskStorageSummaryDTO], None] | None = None
    ) -> None:
        if callable(ao_concluir):
            ao_concluir(DiskStorageSummaryDTO())

    def limpar_sobras_armazenamento(
        self,
        incluir_sobras_temp: bool = True,
        incluir_orfaos_biblioteca: bool = False,
        ao_concluir: Callable[[OrphanCleanupResultDTO], None] | None = None,
    ) -> None:
        if callable(ao_concluir):
            ao_concluir(OrphanCleanupResultDTO(mensagem="Nenhuma sobra removivel foi encontrada."))

    def migrar_temp_downloads_legado(
        self, ao_concluir: Callable[[LibraryMigrationResultDTO], None] | None = None
    ) -> None:
        dto = LibraryMigrationResultDTO(
            True,
            True,
            self._config.library_dir,
            self._config.library_dir,
            0,
            0,
            0,
            self._config.temp_downloads_dir,
            "Nenhuma pasta _temp_downloads legada pendente (simulada).",
        )
        if callable(ao_concluir):
            ao_concluir(dto)

    def open_logs_folder(self) -> None:
        self._view.log("[INFO] Pasta de logs aberta (simulado).")

    def abrir_pasta_banco(self) -> None:
        self._view.log("[MOCK][DEV] Pasta do banco aberta (simulado).")

    def abrir_pasta_cache(self) -> None:
        self._view.log("[MOCK][DEV] Pasta de cache aberta (simulado).")

    def definir_nivel_log(self, nivel: str) -> None:
        self._view.log(f"[MOCK][DEV] Nivel de log alterado para {str(nivel).upper()}.")

    def obter_diagnostico_sistema(
        self, ao_concluir: Callable[[DiagnosticoSistemaDTO], None] | None = None
    ) -> None:
        self._view.log("[MOCK][DEV] Coletando diagnostico simulado do sistema...")
        if callable(ao_concluir):
            ao_concluir(
                DiagnosticoSistemaDTO(
                    versao_app=__version__,
                    sistema_operacional="MockOS",
                    python_versao="3.11",
                    dev_mode=self._config.dev_mode,
                    nivel_log="INFO",
                    caminhos={
                        "library_dir": self._config.library_dir,
                        "qb_url": self._config.qb_url,
                    },
                    arquivos_config={
                        "env_existe": False,
                        "preferencias_existe": False,
                        "banco_existe": False,
                        "banco_bytes": 0,
                        "cache_temporada_existe": False,
                    },
                    integracoes={
                        "qbittorrent_online": True,
                        "tradutor_disponivel": True,
                        "mpchc_disponivel": True,
                        "scheduler_ativo": self._scheduler_ativo,
                    },
                    banco={
                        "total_obras": len(self._watchlist),
                        "total_episodios": sum(len(a.episodes) for a in self._watchlist),
                        "episodios_por_status": {},
                    },
                    cache_disco={"capas_arquivos": 0, "capas_bytes": 0},
                )
            )

    def limpar_cache_temporada_e_capas(
        self, ao_concluir: Callable[[CacheCleanupResultDTO], None] | None = None
    ) -> None:
        self._view.log("[MOCK][DEV] Cache limpo (simulado).")
        if callable(ao_concluir):
            ao_concluir(CacheCleanupResultDTO(capas_removidas=0, cache_temporada_removido=0))

    def buscar_versao_pt(
        self,
        episode_id: str,
        ao_concluir: Callable[[ReleaseCandidateDTO | None, str | None], None] | None = None,
    ) -> None:
        self._view.log(f"[MOCK] Buscando versao PT para {episode_id}...")
        if callable(ao_concluir):
            ao_concluir(None, "Nenhum release PT encontrado (simulado).")

    def confirmar_substituicao_pt(self, episode_id: str, candidato: ReleaseCandidateDTO) -> None:
        self._view.log(f"[MOCK] Confirmada substituicao PT para {episode_id}.")

    def cancelar_substituicao_pt(self, episode_id: str) -> None:
        self._view.log(f"[MOCK] Cancelada substituicao PT para {episode_id}.")

    def buscar_animes_por_texto(
        self, query: str, ao_concluir: Callable[[list[AnimeSeasonCardDTO]], None] | None = None
    ) -> None:
        self._view.log(f"[MOCK] Busca textual por '{query}'...")
        if callable(ao_concluir):
            ao_concluir([c for c in self._season_cards if query.lower() in c.canonical_title.lower()])

    def reconciliar_batch_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[BatchReconciliationResultDTO], None] | None = None,
    ) -> None:
        self._view.log(f"[MOCK] Reconciliando pacote Batch local para anime {anilist_id}...")
        if callable(ao_concluir):
            ao_concluir(
                BatchReconciliationResultDTO(
                    anilist_id=anilist_id,
                    mensagem="Reconciliacao de Batch concluida (simulado).",
                )
            )

    def solicitar_traducao_sinopses(
        self, itens: Sequence[tuple[int, str]], forcar: bool = False
    ) -> None:
        _ = (itens, forcar)

    def limpar_assistidos_obra(
        self,
        anilist_id: int,
        ao_concluir: Callable[[WatchedCleanupResultDTO], None] | None = None,
    ) -> None:
        self._view.log(f"[MOCK] Limpando videos assistidos da obra {anilist_id}...")
        if callable(ao_concluir):
            ao_concluir(
                WatchedCleanupResultDTO(
                    anilist_id=anilist_id,
                    mensagem="Limpeza concluida (simulada).",
                )
            )

    def abrir_pasta_obra(self, anilist_id: int) -> None:
        self._view.log(f"[MOCK] Abrindo pasta da obra {anilist_id} (simulado).")

    def obter_animes_recolhidos(self) -> set[int]:
        return set(self._recolhidos)

    def salvar_animes_recolhidos(self, ids: Sequence[int]) -> None:
        self._recolhidos = {int(i) for i in ids}

    def obter_ferramenta(
        self,
        tipo: str,
        modo: str,
        ao_progredir: Callable[[float, str], None],
        ao_concluir: Callable[[ToolActionResultDTO], None],
    ) -> None:
        if tipo == TOOL_MPCHC:
            caminho = self._config.mpchc_exe_path
        elif tipo == TOOL_QBITTORRENT:
            caminho = self._config.qb_exe_path or "C:\\Program Files\\qBittorrent\\qbittorrent.exe"
        else:
            caminho = self._config.tradutor_exe_path
        ao_progredir(1.0, "Concluido (simulado)")
        if callable(ao_concluir):
            ao_concluir(
                ToolActionResultDTO(
                    sucesso=True, caminho=caminho, mensagem=f"{tipo} configurado com sucesso (simulado)."
                )
            )

    def verificar_atualizacoes(
        self,
        manual: bool = False,
        ao_concluir: Callable[[UpdateInfoDTO, UpdateInfoDTO | None], None] | None = None,
    ) -> None:
        app_info = UpdateInfoDTO(
            alvo="omnime",
            versao_atual=__version__,
            versao_disponivel=__version__,
            disponivel=False,
        )
        tdl_info = (
            UpdateInfoDTO(alvo="tradutor", versao_atual="2.9.3", versao_disponivel="2.9.3", disponivel=False)
            if manual
            else None
        )
        if callable(ao_concluir):
            ao_concluir(app_info, tdl_info)

    def aplicar_atualizacao_omnime(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[bool, str], None] | None = None,
    ) -> None:
        if callable(ao_progredir):
            ao_progredir(1.0, "Concluido (simulado)")
        if callable(ao_concluir):
            ao_concluir(False, "Auto-atualizacao desativada em modo simulado.")

    def atualizar_tradutor_bin(
        self,
        ao_progredir: Callable[[float, str], None] | None = None,
        ao_concluir: Callable[[ToolActionResultDTO], None] | None = None,
    ) -> None:
        if callable(ao_progredir):
            ao_progredir(1.0, "Concluido (simulado)")
        if callable(ao_concluir):
            ao_concluir(
                ToolActionResultDTO(
                    sucesso=True,
                    caminho=self._config.tradutor_exe_path,
                    mensagem="Tradutor atualizado (simulado).",
                )
            )

    def ignorar_versao_atualizacao(self, versao: str) -> None:
        self._config = replace(self._config, versao_atualizacao_ignorada=versao)
        self._view.log(f"[MOCK] Versao {versao} ignorada.")

    def on_closing(self) -> None:
        self._view.close()


def main() -> None:
    """Inicia a janela principal do Omnime conectada ao controlador simulado."""
    from omnime.ui.factory import criar_interface

    view = criar_interface()
    controller = MockControladorApp(view)
    controller.load_initial_data()
    view.run()


if __name__ == "__main__":
    main()
