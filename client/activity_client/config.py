import json
import os
from pathlib import Path
from activity_client.paths import config_path
from activity_client.crypto import _protect, _unprotect


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        raise RuntimeError("Client is not enrolled. Run the installer/enrollment command first.")
    data = json.loads(path.read_text(encoding="utf-8"))
    protected = data.pop("device_token_protected", "")
    if protected:
        data["device_token"] = _unprotect(bytes.fromhex(protected)).decode("utf-8")
    return data


def save_config(config: dict) -> None:
    path = config_path()
    payload = dict(config)
    token = payload.pop("device_token", None)
    if token:
        payload["device_token_protected"] = _protect(token.encode("utf-8")).hex()
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temp, path)


def enroll(api_base_url: str, pairing_token: str, device_name: str) -> dict:
    import httpx
    import uuid
    from activity_client import __version__
    install_id_path = config_path().with_name("install-id.txt")
    if install_id_path.exists():
        install_id = install_id_path.read_text(encoding="utf-8").strip()
    else:
        install_id = str(uuid.uuid4())
        install_id_path.write_text(install_id, encoding="utf-8")
    response = httpx.post(
        api_base_url.rstrip("/") + "/api/v1/devices/enroll",
        json={
            "pairing_token": pairing_token,
            "device_name": device_name,
            "install_id": install_id,
            "os_version": f"Windows {os.environ.get('OS', '10/11')}",
            "client_version": __version__,
        },
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()
    config = {
        "api_base_url": api_base_url.rstrip("/"),
        "dashboard_url": api_base_url.rstrip("/"),
        "device_id": data["device_id"],
        "device_token": data["device_token"],
        "capture_interval_seconds": 20,
        "heartbeat_interval_seconds": 45,
        "spool_limit_gb": 20,
        "capture_enabled": True,
    }
    save_config(config)
    return config
