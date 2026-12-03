"""Ed25519 signing of the published list. Devices verify before applying."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

KEY_DIR = Path("keys")


def keygen(force: bool = False) -> tuple[Path, Path]:
    KEY_DIR.mkdir(exist_ok=True)
    priv, pub = KEY_DIR / "noai_signing.key", KEY_DIR / "noai_signing.pub"
    if priv.exists() and not force:
        return priv, pub
    k = Ed25519PrivateKey.generate()
    priv.write_bytes(k.private_bytes(serialization.Encoding.PEM,
                                     serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    pub.write_bytes(k.public_key().public_bytes(serialization.Encoding.PEM,
                                                serialization.PublicFormat.SubjectPublicKeyInfo))
    priv.chmod(0o600)
    return priv, pub


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sign(payload: dict, priv_path: Path = KEY_DIR / "noai_signing.key") -> dict:
    key = serialization.load_pem_private_key(priv_path.read_bytes(), password=None)
    assert isinstance(key, Ed25519PrivateKey)
    body = canonical(payload)
    sig = key.sign(body)
    return {
        "payload": payload,
        "signature": {
            "alg": "Ed25519",
            "sha256": hashlib.sha256(body).hexdigest(),
            "sig": base64.b64encode(sig).decode(),
        },
    }


def verify(signed: dict, pub_path: Path = KEY_DIR / "noai_signing.pub") -> bool:
    key = serialization.load_pem_public_key(pub_path.read_bytes())
    assert isinstance(key, Ed25519PublicKey)
    body = canonical(signed["payload"])
    if hashlib.sha256(body).hexdigest() != signed["signature"]["sha256"]:
        return False
    try:
        key.verify(base64.b64decode(signed["signature"]["sig"]), body)
        return True
    except Exception:
        return False
