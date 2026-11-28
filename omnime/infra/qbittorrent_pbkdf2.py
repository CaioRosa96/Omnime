"""Geracao de senha segura e hash PBKDF2-HMAC-SHA512 compativel com qBittorrent 4.x/5.x."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Optional

PBKDF2_ITERACOES = 100_000
PBKDF2_SALT_BYTES = 16
PBKDF2_KEY_BYTES = 64
_PREFIXO_QT_BYTEARRAY = "@ByteArray("
_SUFIXO_QT_BYTEARRAY = ")"


def gerar_senha_webui(tamanho_bytes: int = 24) -> str:
    """Gera senha aleatoria criptograficamente forte para a WebUI isolada."""
    return secrets.token_urlsafe(max(16, int(tamanho_bytes)))


def gerar_hash_pbkdf2_qbittorrent(senha: str, salt: Optional[bytes] = None) -> str:
    """Deriva hash PBKDF2-HMAC-SHA512 no formato nativo WebUI\\Password_PBKDF2 do qBittorrent."""
    if not senha:
        raise ValueError("A senha da WebUI nao pode ser vazia para gerar hash PBKDF2.")
    salt_bytes = salt if salt is not None else secrets.token_bytes(PBKDF2_SALT_BYTES)
    chave = hashlib.pbkdf2_hmac(
        "sha512",
        senha.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERACOES,
        dklen=PBKDF2_KEY_BYTES,
    )
    salt_b64 = base64.b64encode(salt_bytes).decode("ascii")
    chave_b64 = base64.b64encode(chave).decode("ascii")
    return f'{_PREFIXO_QT_BYTEARRAY}{salt_b64}:{chave_b64}{_SUFIXO_QT_BYTEARRAY}'


def validar_hash_pbkdf2_qbittorrent(senha: str, hash_ini: str) -> bool:
    """Verifica se uma senha corresponde ao valor WebUI\\Password_PBKDF2 salvo no INI."""
    if not senha or not hash_ini:
        return False
    bruto = hash_ini.strip().strip('"').strip("'")
    if not (bruto.startswith(_PREFIXO_QT_BYTEARRAY) and bruto.endswith(_SUFIXO_QT_BYTEARRAY)):
        return False
    miolo = bruto[len(_PREFIXO_QT_BYTEARRAY) : -len(_SUFIXO_QT_BYTEARRAY)]
    if ":" not in miolo:
        return False
    salt_b64, chave_b64 = miolo.split(":", 1)
    try:
        salt_bytes = base64.b64decode(salt_b64.encode("ascii"), validate=True)
        chave_esperada = base64.b64decode(chave_b64.encode("ascii"), validate=True)
    except Exception:
        return False
    if len(salt_bytes) != PBKDF2_SALT_BYTES or len(chave_esperada) != PBKDF2_KEY_BYTES:
        return False
    chave_calculada = hashlib.pbkdf2_hmac(
        "sha512",
        senha.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERACOES,
        dklen=PBKDF2_KEY_BYTES,
    )
    return hmac.compare_digest(chave_calculada, chave_esperada)
