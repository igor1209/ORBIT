"""AES-256-GCM for stored credentials. The key comes from ORBIT_SECRET_KEY, never the DB.

The associated data binds each ciphertext to its organization and credential id, so a row
copied to another tenant or credential does not decrypt.
"""

import base64
import os
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from orbit.core.config import Settings
from orbit.core.errors import DomainError

KEY_BYTES = 32
NONCE_BYTES = 12


class VaultUnavailable(DomainError):
    status_code = 503


def _cipher(settings: Settings) -> AESGCM:
    if settings.secret_key is None:
        raise VaultUnavailable(
            "vault_unavailable", "Set ORBIT_SECRET_KEY to store credentials and run AI agents"
        )
    key = base64.b64decode(settings.secret_key.get_secret_value())
    if len(key) != KEY_BYTES:
        raise VaultUnavailable("vault_unavailable", "ORBIT_SECRET_KEY must decode to 32 bytes")
    return AESGCM(key)


def _aad(org_id: uuid.UUID, credential_id: uuid.UUID) -> bytes:
    return org_id.bytes + credential_id.bytes


def encrypt(settings: Settings, org_id: uuid.UUID, credential_id: uuid.UUID, secret: str) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + _cipher(settings).encrypt(nonce, secret.encode(), _aad(org_id, credential_id))


def decrypt(settings: Settings, org_id: uuid.UUID, credential_id: uuid.UUID, blob: bytes) -> str:
    nonce, ciphertext = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
    return _cipher(settings).decrypt(nonce, ciphertext, _aad(org_id, credential_id)).decode()
