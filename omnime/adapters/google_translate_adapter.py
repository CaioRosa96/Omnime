"""Adaptador leve de traducao de sinopses via endpoint publico do Google Translate."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional

import requests
from requests.adapters import HTTPAdapter

from ..logger import app_logger
from ..ports.synopsis_translator_port import SynopsisTranslatorPort

_ENDPOINT_PADRAO = "https://translate.googleapis.com/translate_a/single"
_TAMANHO_MAX_BLOCO = 3500


def _dividir_em_blocos(texto: str, limite: int = _TAMANHO_MAX_BLOCO) -> list[str]:
    """Divide textos extensos preservando fronteiras de frase ou quebra de linha."""
    limpo = texto.strip()
    if len(limpo) <= limite:
        return [limpo] if limpo else []
    blocos: list[str] = []
    restante = limpo
    while len(restante) > limite:
        corte = max(
            restante.rfind("\n", 0, limite),
            restante.rfind(". ", 0, limite),
            restante.rfind(" ", 0, limite),
        )
        if corte <= 0:
            corte = limite
        else:
            corte += 1
        blocos.append(restante[:corte].strip())
        restante = restante[corte:].strip()
    if restante:
        blocos.append(restante)
    return [b for b in blocos if b]


def _extrair_texto_traduzido(payload: Any) -> Optional[str]:
    """Extrai o texto concatenado da estrutura JSON retornada pelo endpoint translate_a."""
    if not isinstance(payload, list) or not payload:
        return None
    sentencas = payload[0]
    if not isinstance(sentencas, list):
        return None
    partes: list[str] = []
    for item in sentencas:
        if isinstance(item, list) and item and isinstance(item[0], str):
            partes.append(item[0])
    resultado = "".join(partes).strip()
    return resultado or None


class GoogleTranslateAdapter(SynopsisTranslatorPort):
    """Cliente HTTP resiliente para traducao de sinopses com retry exponencial e disjuntor."""

    def __init__(
        self,
        endpoint_url: str = _ENDPOINT_PADRAO,
        timeout: float = 8.0,
        max_retries: int = 3,
        limiar_falhas: int = 3,
        cooldown_segundos: float = 120.0,
        session_factory: Optional[Callable[[], Any]] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
        time_fn: Optional[Callable[[], float]] = None,
    ) -> None:
        self._endpoint_url = endpoint_url
        self._timeout = float(timeout)
        self._max_retries = max(1, int(max_retries))
        self._limiar_falhas = max(1, int(limiar_falhas))
        self._cooldown_segundos = max(1.0, float(cooldown_segundos))
        self._session_factory = session_factory
        self._sleep = sleep_fn or time.sleep
        self._now = time_fn or time.monotonic
        self._thread_local = threading.local()
        self._sessoes_lock = threading.Lock()
        self._sessoes: list[Any] = []
        self._disjuntor_lock = threading.Lock()
        self._falhas_consecutivas = 0
        self._aberto_ate = 0.0

    def _obter_sessao(self) -> Any:
        sessao = getattr(self._thread_local, "session", None)
        if sessao is None:
            if self._session_factory is not None:
                sessao = self._session_factory()
            else:
                sessao = requests.Session()
                adaptador = HTTPAdapter(pool_connections=4, pool_maxsize=4)
                sessao.mount("https://", adaptador)
                sessao.mount("http://", adaptador)
            self._thread_local.session = sessao
            with self._sessoes_lock:
                self._sessoes.append(sessao)
        return sessao

    def fechar(self) -> None:
        """Fecha todas as sessoes HTTP persistentes criadas pelas threads do adaptador."""
        with self._sessoes_lock:
            sessoes = list(self._sessoes)
            self._sessoes.clear()
        self._thread_local.session = None
        for sessao in sessoes:
            try:
                sessao.close()
            except Exception:
                pass

    def esta_disponivel(self) -> bool:
        """Indica se o disjuntor esta fechado e apto a aceitar novas traducoes."""
        with self._disjuntor_lock:
            return self._now() >= self._aberto_ate

    def _registrar_sucesso(self) -> None:
        with self._disjuntor_lock:
            self._falhas_consecutivas = 0
            self._aberto_ate = 0.0

    def _registrar_falha(self, abrir_imediato: bool = False) -> None:
        with self._disjuntor_lock:
            if abrir_imediato:
                self._falhas_consecutivas = self._limiar_falhas
                self._aberto_ate = self._now() + self._cooldown_segundos
                return
            self._falhas_consecutivas += 1
            if self._falhas_consecutivas >= self._limiar_falhas:
                self._aberto_ate = self._now() + self._cooldown_segundos

    @staticmethod
    def _normalizar_destino(idioma_destino: str) -> str:
        limpo = (idioma_destino or "pt").strip().lower()
        if limpo in ("pt-br", "pt_br", "por"):
            return "pt"
        return limpo or "pt"

    def _traduzir_bloco(self, bloco: str, destino: str) -> Optional[str]:
        sessao = self._obter_sessao()
        for tentativa in range(self._max_retries):
            if not self.esta_disponivel():
                return None
            try:
                resp = sessao.get(
                    self._endpoint_url,
                    params={
                        "client": "gtx",
                        "sl": "auto",
                        "tl": destino,
                        "dt": "t",
                        "q": bloco,
                    },
                    timeout=self._timeout,
                )
                status = int(resp.status_code)
                if status in (400, 401, 403, 404):
                    return None
                if status == 429:
                    self._registrar_falha(abrir_imediato=True)
                    app_logger.warning("[TRADUTOR_SINOPSE] Limite HTTP 429; disjuntor aberto temporariamente.")
                    return None
                if status >= 500:
                    raise requests.HTTPError(f"HTTP {status}", response=resp)
                resp.raise_for_status()
                texto = _extrair_texto_traduzido(resp.json())
                if texto is not None:
                    self._registrar_sucesso()
                return texto
            except (requests.RequestException, ValueError) as exc:
                self._registrar_falha(abrir_imediato=False)
                if tentativa + 1 >= self._max_retries or not self.esta_disponivel():
                    app_logger.debug("[TRADUTOR_SINOPSE] Falha ao traduzir sinopse: %s", exc)
                    return None
                self._sleep(0.5 * (2 ** tentativa))
        return None

    def traduzir_texto(self, texto: str, idioma_destino: str = "pt") -> Optional[str]:
        """Traduz texto livre para o idioma alvo, retornando None em caso de indisponibilidade."""
        bruto = (texto or "").strip()
        if not bruto or not self.esta_disponivel():
            return None
        destino = self._normalizar_destino(idioma_destino)
        blocos = _dividir_em_blocos(bruto)
        traduzidos: list[str] = []
        for bloco in blocos:
            parte = self._traduzir_bloco(bloco, destino)
            if not parte:
                return None
            traduzidos.append(parte)
        return " ".join(traduzidos).strip() or None
