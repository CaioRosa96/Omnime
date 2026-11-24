"""Testes unitarios para o consolidador de contexto do Gemini Web."""

from pathlib import Path

from gerar_contexto_gemini import AgrupadorContexto, ConfiguracaoAgrupador


def test_agrupador_contexto_omnime_camadas_limite_10(tmp_path: Path) -> None:
    """Valida se o agrupador no Omnime gera os arquivos esperados sem exceder o teto."""
    pasta_raiz = tmp_path / "projeto_omnime"
    pasta_raiz.mkdir()

    (pasta_raiz / "Omnime.py").write_text("print('Omnime')", encoding="utf-8")
    (pasta_raiz / ".env").write_text("SENHA=secreta", encoding="utf-8")

    (pasta_raiz / "omnime").mkdir()
    (pasta_raiz / "omnime" / "config.py").write_text("CONFIG = 1", encoding="utf-8")

    (pasta_raiz / "omnime" / "domain").mkdir()
    (pasta_raiz / "omnime" / "domain" / "models.py").write_text("class Anime: pass", encoding="utf-8")

    (pasta_raiz / "omnime" / "ports").mkdir()
    (pasta_raiz / "omnime" / "ports" / "port.py").write_text("class Port: pass", encoding="utf-8")

    (pasta_raiz / "tests").mkdir()
    (pasta_raiz / "tests" / "conftest.py").write_text("# fixtures", encoding="utf-8")

    pasta_saida = tmp_path / "saida_contexto"

    config = ConfiguracaoAgrupador(
        diretorio_raiz=pasta_raiz,
        diretorio_saida=pasta_saida,
        modo="camadas",
        gerar_unificado=True,
    )
    agrupador = AgrupadorContexto(config)
    resumos = agrupador.executar()

    assert len(resumos) <= 8

    arquivos_saida = {f.name for f in pasta_saida.iterdir()}
    assert "01_raiz_e_build.md" in arquivos_saida
    assert "02_omnime_core.md" in arquivos_saida
    assert "03_domain_e_ports.md" in arquivos_saida
    assert "08_testes.md" in arquivos_saida
    assert "00_PROJETO_COMPLETO.md" in arquivos_saida
    assert "INDICE.md" in arquivos_saida


def test_agrupador_projeto_generico_qualquer_linguagem(tmp_path: Path) -> None:
    """Valida se o agrupador funciona em um projeto generico com muitas pastas em TS/Java."""
    pasta_raiz = tmp_path / "projeto_qualquer"
    pasta_raiz.mkdir()

    # Cria 12 pastas para forçar auto-agrupamento no teto de 8
    for i in range(12):
        pasta = pasta_raiz / f"modulo_{i}"
        pasta.mkdir()
        (pasta / f"servico_{i}.ts").write_text(f"export const item{i} = {i};", encoding="utf-8")

    pasta_saida = tmp_path / "saida_generica"

    config = ConfiguracaoAgrupador(
        diretorio_raiz=pasta_raiz,
        diretorio_saida=pasta_saida,
        max_itens=8,
        modo="auto",
    )
    agrupador = AgrupadorContexto(config)
    resumos = agrupador.executar()

    # Deve respeitar o max_itens mesmo tendo 12 pastas de codigo
    assert len(resumos) <= 8

    arquivos_gerados = [f.name for f in pasta_saida.iterdir() if f.name.endswith(".md") and f.name != "INDICE.md" and f.name != "00_PROJETO_COMPLETO.md"]
    assert len(arquivos_gerados) <= 8

    # Verifica se os codigos .ts estao presentes
    primeiro_arquivo = pasta_saida / arquivos_gerados[0]
    conteudo = primeiro_arquivo.read_text(encoding="utf-8")
    assert "```typescript" in conteudo
    assert "export const item" in conteudo
