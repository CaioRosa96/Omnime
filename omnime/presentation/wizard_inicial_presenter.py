"""Presenter puro (Zero-GUI) do Assistente de Configuracao Inicial Bloqueante."""
from __future__ import annotations

from dataclasses import dataclass, replace

from .contracts import AppConfigDTO, SystemStatusDTO
from .onboarding_presenter import OnboardingItemVM, apresentar_banner_onboarding

PASSO_BOAS_VINDAS = 0
PASSO_DEPENDENCIAS = 1
PASSO_CONCLUIDO = 2

PERFIL_RECOMENDADO = "recomendado"
PERFIL_COMPACTO = "compacto"
PERFIL_PERSONALIZADO = "personalizado"


@dataclass(frozen=True, slots=True)
class PerfilInicialOptionVM:
    """Opcao de perfil inicial exibida no Passo 1 do assistente."""

    chave: str
    titulo: str
    descricao: str


@dataclass(frozen=True, slots=True)
class WizardInicialVM:
    """Estado derivado de bloqueio e checklist 4/4 do assistente inicial."""

    bloqueado: bool
    prontos_count: int
    total_count: int
    titulo: str
    subtitulo: str
    itens: tuple[OnboardingItemVM, ...]


def listar_perfis_iniciais() -> tuple[PerfilInicialOptionVM, ...]:
    """Retorna os 3 perfis iniciais disponiveis no Passo 1 do assistente."""
    return (
        PerfilInicialOptionVM(
            chave=PERFIL_RECOMENDADO,
            titulo="Recomendado (Automático)",
            descricao=(
                "Configura tudo automaticamente para você assistir com legendas em português, "
                "baixando e limpando episódios concluídos sem complicação."
            ),
        ),
        PerfilInicialOptionVM(
            chave=PERFIL_COMPACTO,
            titulo="Compacto (Economia de Espaço)",
            descricao=(
                "Prioriza menor uso de disco: remove automaticamente vídeos assistidos, "
                "fecha compartilhamentos extras ao sair e mantém a Biblioteca enxuta."
            ),
        ),
        PerfilInicialOptionVM(
            chave=PERFIL_PERSONALIZADO,
            titulo="Personalizado (Avançado)",
            descricao=(
                "Permite escolher pastas separadas para a Biblioteca e downloads em andamento "
                "antes de verificar as ferramentas necessárias."
            ),
        ),
    )


def aplicar_perfil_inicial_em_config(
    config_base: AppConfigDTO,
    perfil: str,
    library_dir: str,
    temp_downloads_dir: str = "",
) -> AppConfigDTO:
    """Aplica o perfil inicial escolhido preservando credenciais e caminhos validos."""
    chave = str(perfil or PERFIL_RECOMENDADO).strip().lower()
    lib = str(library_dir or "").strip() or config_base.library_dir
    temp = str(temp_downloads_dir or "").strip() if chave == PERFIL_PERSONALIZADO else ""
    if chave in (PERFIL_RECOMENDADO, PERFIL_COMPACTO):
        return replace(
            config_base,
            library_dir=lib,
            temp_downloads_dir="",
            auto_delete_watched_video=True,
            auto_translate_synopses=True,
            qb_modo="gerenciado",
            qb_encerrar_ao_sair=True,
            verificar_atualizacoes_auto=True,
        )
    return replace(
        config_base,
        library_dir=lib,
        temp_downloads_dir=temp,
    )


def avaliar_wizard_inicial(status: SystemStatusDTO | None) -> WizardInicialVM:
    """Indica se o aplicativo deve permanecer bloqueado no assistente 4/4."""
    if status is None:
        return WizardInicialVM(
            bloqueado=False,
            prontos_count=0,
            total_count=4,
            titulo="Preparando verificação inicial...",
            subtitulo="Conferindo ferramentas instaladas no sistema.",
            itens=(),
        )
    banner_vm = apresentar_banner_onboarding(status, dispensado=False)
    bloqueado = banner_vm.prontos_count < banner_vm.total_count
    titulo = (
        f"Prepare o Omnime para começar ({banner_vm.prontos_count}/{banner_vm.total_count} prontos)"
        if bloqueado
        else "Tudo pronto para começar!"
    )
    subtitulo = (
        "Para pesquisar, baixar e legendar animes sem erros, todas as 4 ferramentas "
        "abaixo precisam estar prontas."
        if bloqueado
        else "Todas as ferramentas essenciais foram verificadas e estão funcionando."
    )
    return WizardInicialVM(
        bloqueado=bloqueado,
        prontos_count=banner_vm.prontos_count,
        total_count=banner_vm.total_count,
        titulo=titulo,
        subtitulo=subtitulo,
        itens=banner_vm.itens,
    )
