import os
from pathlib import Path
from cryptography.fernet import Fernet


def _protect(raw: bytes) -> bytes:
    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is required for production key protection.")
    import win32crypt
    return win32crypt.CryptProtectData(raw, "Team Activity Monitor key", None, None, None,
                                       win32crypt.CRYPTPROTECT_LOCAL_MACHINE)


def _unprotect(blob: bytes) -> bytes:
    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is required for production key protection.")
    import win32crypt
    return win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1]


def load_or_create_fernet_key(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return _unprotect(path.read_bytes())
    key = Fernet.generate_key()
    protected = _protect(key)
    with path.open("xb") as handle:
        handle.write(protected)
        handle.flush()
        os.fsync(handle.fileno())
    return key


def encrypt_bytes(data: bytes, key: bytes) -> bytes:
    return Fernet(key).encrypt(data)


def decrypt_bytes(data: bytes, key: bytes) -> bytes:
    return Fernet(key).decrypt(data)
