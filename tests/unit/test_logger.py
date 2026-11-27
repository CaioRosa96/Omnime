"""Testes unitarios para o sistema de logging estruturado do Omnime."""
from __future__ import annotations

import logging
import os
from datetime import datetime
from omnime import InfoVersao, __version__
from omnime.logger import (
    VERSAO_APP,
    HandlerArquivoComTeto,
    escolher_diretorio_logs,
    expurgar_logs_antigos,
)


def test_versao_app_alinhada_com_init():
    assert VERSAO_APP == __version__ == InfoVersao.NUMERO


def test_escolher_diretorio_logs_com_sonda_valida(tmp_path):
    pasta_teste = str(tmp_path / "logs_teste")
    resultado = escolher_diretorio_logs(pasta_teste)
    assert os.path.isdir(resultado)
    assert os.path.abspath(resultado) == os.path.abspath(pasta_teste)


def test_expurgar_logs_antigos(tmp_path):
    pasta = tmp_path / "rotacao"
    pasta.mkdir()
    hoje = datetime(2026, 11, 14)

    # Cria log de 2 dias atras (nao deve expurgar com retencao de 7 dias)
    log_recente = pasta / "omnime_20261112.log"
    log_recente.write_text("recente", encoding="utf-8")

    # Cria log de 10 dias atras (deve expurgar)
    log_antigo = pasta / "omnime_20261104.log"
    log_antigo.write_text("antigo", encoding="utf-8")

    removidos = expurgar_logs_antigos(str(pasta), dias_retencao=7, referencia=hoje)
    assert removidos == 1
    assert log_recente.exists()
    assert not log_antigo.exists()


def test_handler_arquivo_com_teto(tmp_path):
    caminho_log = str(tmp_path / "teste_teto.log")
    teto_pequeno = 120  # 120 bytes
    handler = HandlerArquivoComTeto(caminho_log, max_bytes=teto_pequeno)
    formatter = logging.Formatter("%(message)s")
    handler.setFormatter(formatter)

    test_logger = logging.getLogger("TesteTetoLogger")
    test_logger.setLevel(logging.INFO)
    test_logger.handlers = [handler]

    # Emite mensagens que excedem o teto
    for i in range(10):
        test_logger.info(f"Mensagem de teste longa numero {i} para estourar o limite de bytes do arquivo")

    handler.close()
    tamanho_final = os.path.getsize(caminho_log)
    # Deve respeitar aproximadamente o teto com o aviso final sem explodir
    assert tamanho_final >= teto_pequeno
    with open(caminho_log, "r", encoding="utf-8") as f:
        conteudo = f.read()
    assert "Limite diario de log atingido" in conteudo


def test_importar_logger_nao_cria_arquivo_nem_stream_em_import_time(tmp_path) -> None:
    """Importar omnime.logger anexa NullHandler sem efeitos colaterais em disco."""
    import subprocess
    import sys

    pasta_logs = tmp_path / "logs_import"
    env = os.environ.copy()
    env["OMNIME_LOG_DIR"] = str(pasta_logs)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import logging, omnime.logger; "
            "lg = logging.getLogger('Omnime'); "
            "assert len(lg.handlers) == 1 and isinstance(lg.handlers[0], logging.NullHandler)",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 0, proc.stderr
    assert not pasta_logs.exists()
