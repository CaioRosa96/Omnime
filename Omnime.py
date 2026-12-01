"""Ponto de entrada desktop oficial da aplicacao Omnime."""
from __future__ import annotations

import argparse
from collections.abc import Sequence

from omnime.bootstrap import criar_config_store, criar_controlador, criar_orquestrador
from omnime.logger import setup_logger
from omnime.preferencias_portateis import PreferenciasPortateis
from omnime.presentation.theme_tokens import TEMAS_SUPORTADOS
from omnime.ui.factory import criar_interface

_TEMAS_SUPORTADOS = tuple(t.chave for t in TEMAS_SUPORTADOS)


def _criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="Omnime",
        description="Gerenciador autonomo de animes de temporada, torrents, legendas e reproducao.",
    )
    parser.add_argument(
        "--tema",
        choices=_TEMAS_SUPORTADOS,
        default=None,
        help="Tema visual inicial da interface desktop.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Inicia a interface com dados simulados para validacao visual offline.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Valida configuracoes, SQLite e integracoes externas sem abrir a janela grafica.",
    )
    return parser


def _executar_verificacao_sistema() -> int:
    store = criar_config_store()
    cfg = store.carregar()
    orquestrador = criar_orquestrador(config_store=store)
    try:
        status = orquestrador.obter_status_sistema()
        modo_qb = status.get("qbittorrent_modo", cfg.qb_modo)
        cod_qb = status.get("qbittorrent_status_codigo", "")
        sufixo_qb = f" ({modo_qb}, {cod_qb})" if cod_qb else f" ({modo_qb})"
        print("Omnime Diagnostics [OK]")
        print(f"  Biblioteca : {cfg.library_dir}")
        print(f"  Banco WAL  : {cfg.db_path}")
        print(f"  qBittorrent: {'ONLINE' if status['qbittorrent_online'] else 'OFFLINE'} ({cfg.qb_url}){sufixo_qb}")
        print(f"  Tradutor   : {'DISPONIVEL' if status['tradutor_disponivel'] else 'AUSENTE'}")
        print(f"  MKVToolNix : {'DISPONIVEL' if status.get('mkvtoolnix_disponivel', True) else 'AUSENTE'}")
        print(f"  MPC-HC     : {'DISPONIVEL' if status['mpchc_disponivel'] else 'AUSENTE'}")
        return 0
    finally:
        orquestrador.encerrar()


def main(argv: Sequence[str] | None = None) -> int:
    """Inicializa logs, seleciona modo de execucao e inicia a interface MVC."""
    logger = setup_logger()
    args = _criar_parser().parse_args(list(argv) if argv is not None else None)

    if args.check:
        return _executar_verificacao_sistema()

    tema_inicial = args.tema or PreferenciasPortateis.obter_tema(padrao="escuro")

    if args.mock:
        from prototipo_interface_omnime import MockControladorApp

        logger.info("Iniciando Omnime em modo visual simulado (--mock).")
        view = criar_interface(tema_inicial=tema_inicial)
        controlador_mock = MockControladorApp(view)
        view.schedule(50, controlador_mock.load_initial_data)
        view.run()
        return 0

    logger.info("Iniciando Omnime desktop em modo producao.")
    view = criar_interface(tema_inicial=tema_inicial)
    controlador = criar_controlador(view)
    view.schedule(80, controlador.load_initial_data)
    view.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
