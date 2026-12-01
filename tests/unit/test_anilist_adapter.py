"""Testes unitarios isolados do AniListAdapter (MetadataPort)."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from omnime.adapters.anilist_adapter import AniListAdapter
from omnime.domain.enums import MediaType
from omnime.ports.metadata_port import MetadataPort


def _criar_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGBA", (400, 600), color=(30, 100, 200, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_anilist_adapter_satisfaz_contrato_metadata_port(tmp_path: Path) -> None:
    adapter = AniListAdapter(capas_dir=str(tmp_path))
    assert isinstance(adapter, MetadataPort)


def test_buscar_temporada_converte_payload_e_limpa_html(tmp_path: Path) -> None:
    adapter = AniListAdapter(capas_dir=str(tmp_path))
    payload = {
        "data": {
            "Page": {
                "media": [
                    {
                        "id": 154587,
                        "idMal": 52991,
                        "episodes": 28,
                        "status": "RELEASING",
                        "description": "<p>Jornada de <i>Frieren</i>.<br>Fantasia.</p>",
                        "synonyms": ["Frieren", "Sousou no Frieren"],
                        "title": {
                            "romaji": "Sousou no Frieren",
                            "english": "Frieren: Beyond Journey's End",
                            "native": "葬送のフリーレン",
                        },
                        "coverImage": {"large": "https://img.anilist.co/154587.jpg"},
                        "studios": {"nodes": [{"name": "Madhouse"}]},
                        "nextAiringEpisode": {"episode": 14, "airingAt": 1763208000},
                        "airingSchedule": {"nodes": [{"episode": 13, "airingAt": 1762603200}]},
                    }
                ]
            }
        }
    }
    resp = MagicMock(status_code=200)
    resp.json.return_value = payload

    with patch("omnime.adapters.anilist_adapter.requests.Session.post", return_value=resp) as mock_post:
        itens = adapter.buscar_temporada(season="fall", year=2026)

    assert mock_post.call_count == 1
    assert mock_post.call_args.kwargs["json"]["variables"] == {"season": "FALL", "year": 2026}
    assert len(itens) == 1
    anime = itens[0]
    assert anime.anilist_id == 154587
    assert anime.mal_id == 52991
    assert anime.canonical_title == "Sousou no Frieren"
    assert anime.studio == "Madhouse"
    assert anime.synopsis_short == "Jornada de Frieren . Fantasia."
    assert anime.next_episode_number == 14
    assert 0 <= anime.weekday_index <= 6
    assert ":" in anime.airing_time_local
    assert "Frieren: Beyond Journey's End" in anime.aliases
    assert len(anime.aliases) == len(set(anime.aliases))


def test_buscar_temporada_paginacao_has_next_page(tmp_path: Path) -> None:
    """Verifica se a busca consome multiplas paginas quando hasNextPage for True."""
    adapter = AniListAdapter(capas_dir=str(tmp_path))
    p1 = {
        "data": {
            "Page": {
                "pageInfo": {"hasNextPage": True},
                "media": [{"id": 101, "title": {"romaji": "Anime 101"}}],
            }
        }
    }
    p2 = {
        "data": {
            "Page": {
                "pageInfo": {"hasNextPage": False},
                "media": [{"id": 102, "title": {"romaji": "Anime 102"}}],
            }
        }
    }
    r1 = MagicMock(status_code=200)
    r1.json.return_value = p1
    r2 = MagicMock(status_code=200)
    r2.json.return_value = p2

    with patch("omnime.adapters.anilist_adapter.requests.Session.post", side_effect=[r1, r2]) as mock_post:
        itens = adapter.buscar_temporada(season="winter", year=2026)

    assert mock_post.call_count == 2
    assert len(itens) == 2
    assert [i.anilist_id for i in itens] == [101, 102]


def test_obter_detalhes_obra_e_buscar_personagens(tmp_path: Path) -> None:
    adapter = AniListAdapter(capas_dir=str(tmp_path))
    resp_det = MagicMock(status_code=200)
    resp_det.json.return_value = {
        "data": {
            "Media": {
                "id": 139587,
                "idMal": 49891,
                "format": "TV",
                "synonyms": ["TenKen"],
                "title": {"romaji": "Tensei Shitara Ken Deshita", "english": "Reincarnated as a Sword", "native": None},
            }
        }
    }
    with patch("omnime.adapters.anilist_adapter.requests.Session.post", return_value=resp_det):
        identidade = adapter.obter_detalhes_obra(139587)

    assert identidade is not None
    assert identidade.media_id == "anilist:139587"
    assert identidade.media_type == MediaType.ANIME_TV
    assert identidade.external_ids["mal"] == 49891
    assert "TenKen" in identidade.aliases
    assert adapter.obter_detalhes_obra("invalido") is None

    resp_chars = MagicMock(status_code=200)
    resp_chars.json.return_value = {
        "data": {
            "Media": {
                "characters": {
                    "nodes": [
                        {"name": {"full": "Fran", "first": "Fran", "last": None}},
                        {"name": {"full": "Amanda O'Neill", "first": "Amanda", "last": "O'Neill"}},
                    ]
                }
            }
        }
    }
    with patch("omnime.adapters.anilist_adapter.requests.Session.post", return_value=resp_chars):
        nomes = adapter.buscar_personagens(139587)

    assert nomes[0] == "Amanda O'Neill"
    assert nomes[-1] == "Fran"
    assert nomes.count("Fran") == 1


def test_retry_transitorio_vs_aborto_404_e_cache_capa(tmp_path: Path) -> None:
    adapter = AniListAdapter(capas_dir=str(tmp_path), max_retries=3)

    resp_500 = MagicMock(status_code=500)
    resp_ok = MagicMock(status_code=200)
    resp_ok.json.return_value = {"data": {"Page": {"media": []}}}

    with (
        patch("omnime.adapters.anilist_adapter.time.sleep") as mock_sleep,
        patch("omnime.adapters.anilist_adapter.requests.Session.post", side_effect=[resp_500, resp_ok]) as mock_post,
    ):
        res = adapter.buscar_temporada("SPRING", 2026)

    assert res == []
    assert mock_post.call_count == 2
    mock_sleep.assert_called_once_with(0.5)

    resp_404 = MagicMock(status_code=404)
    with (
        patch("omnime.adapters.anilist_adapter.time.sleep") as mock_sleep,
        patch("omnime.adapters.anilist_adapter.requests.Session.post", return_value=resp_404) as mock_post_404,
    ):
        assert adapter.obter_detalhes_obra(999999) is None

    assert mock_post_404.call_count == 1
    mock_sleep.assert_not_called()

    resp_img = MagicMock(status_code=200, content=_criar_png_bytes())
    with patch("omnime.adapters.anilist_adapter.requests.Session.get", return_value=resp_img) as mock_get:
        caminho = adapter.baixar_capa(154587, "https://img.anilist.co/154587.jpg")
        caminho_cache = adapter.baixar_capa(154587, "https://img.anilist.co/154587.jpg")

    assert caminho == str(tmp_path / "154587.jpg")
    assert caminho_cache == caminho
    assert mock_get.call_count == 1
    with Image.open(caminho) as salvo:
        assert salvo.size[0] <= 220 and salvo.size[1] <= 310


def test_anilist_adapter_reutiliza_sessao_http_e_fecha_limpo(tmp_path: Path) -> None:
    """Garante reuso de requests.Session na thread, escrita atomica sem sobra .tmp e fechamento limpo."""
    adapter = AniListAdapter(capas_dir=str(tmp_path))
    s1 = adapter._obter_sessao()
    s2 = adapter._obter_sessao()
    assert s1 is s2

    resp_img = MagicMock(status_code=200, content=_criar_png_bytes())
    with patch.object(s1, "get", return_value=resp_img) as mock_get:
        caminho = adapter.baixar_capa(1001, "https://img.anilist.co/1001.jpg")

    assert mock_get.call_count == 1
    assert caminho == str(tmp_path / "1001.jpg")
    assert list(tmp_path.glob("*.tmp")) == []

    with patch.object(s1, "close", wraps=s1.close) as mock_close:
        adapter.fechar()
    mock_close.assert_called_once()
    assert adapter._obter_sessao() is not s1
    adapter.fechar()
