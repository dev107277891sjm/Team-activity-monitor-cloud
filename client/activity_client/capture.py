import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from PIL import Image
import mss
from activity_client.paths import data_root
from activity_client.crypto import load_or_create_fernet_key, encrypt_bytes


def _atomic_write(path: Path, data: bytes) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def capture_composite() -> dict:
    with mss.mss() as screen:
        monitors = screen.monitors
        if len(monitors) < 2:
            raise RuntimeError("No display monitor was detected.")
        virtual = monitors[0]
        shot = screen.grab(virtual)
        image = Image.frombytes("RGB", shot.size, shot.rgb)
        layout = []
        for index, monitor in enumerate(monitors[1:], start=1):
            layout.append({
                "index": index,
                "left": monitor["left"], "top": monitor["top"],
                "width": monitor["width"], "height": monitor["height"],
            })

    original = BytesIO()
    try:
        image.save(original, format="WEBP", lossless=True, method=4)
        original_mime = "image/webp"
    except Exception:
        original = BytesIO()
        image.save(original, format="PNG", optimize=False)
        original_mime = "image/png"
    original_bytes = original.getvalue()

    thumbnail_image = image.copy()
    thumbnail_image.thumbnail((1600, 900), Image.Resampling.LANCZOS)
    thumbnail = BytesIO()
    try:
        thumbnail_image.save(thumbnail, format="WEBP", quality=78, method=4)
        thumbnail_mime = "image/webp"
    except Exception:
        thumbnail = BytesIO()
        thumbnail_image.save(thumbnail, format="PNG", optimize=True)
        thumbnail_mime = "image/png"
    thumbnail_bytes = thumbnail.getvalue()

    screenshot_id = str(uuid.uuid4())
    root = data_root()
    key = load_or_create_fernet_key(root / "spool.key.dpapi")
    original_path = root / "spool" / f"{screenshot_id}.original.enc"
    thumbnail_path = root / "spool" / f"{screenshot_id}.thumb.enc"
    _atomic_write(original_path, encrypt_bytes(original_bytes, key))
    try:
        _atomic_write(thumbnail_path, encrypt_bytes(thumbnail_bytes, key))
    except Exception:
        original_path.unlink(missing_ok=True)
        raise
    captured_at = datetime.now(timezone.utc).isoformat()
    manifest_path = root / "spool" / f"{screenshot_id}.manifest.json"
    manifest = {
        "id": screenshot_id, "captured_at": captured_at,
        "original_path": str(original_path), "thumbnail_path": str(thumbnail_path),
        "sha256": hashlib.sha256(original_bytes).hexdigest(),
        "thumbnail_sha256": hashlib.sha256(thumbnail_bytes).hexdigest(),
        "file_size": len(original_bytes), "thumbnail_size": len(thumbnail_bytes),
        "width": image.width, "height": image.height,
        "monitor_layout": json.dumps({"virtual": virtual, "monitors": layout}),
        "content_type": original_mime, "thumbnail_content_type": thumbnail_mime,
    }
    try:
        _atomic_write(manifest_path, json.dumps(manifest).encode("utf-8"))
    except Exception:
        original_path.unlink(missing_ok=True)
        thumbnail_path.unlink(missing_ok=True)
        raise
    return {
        "id": screenshot_id,
        "manifest_path": str(manifest_path),
        **manifest,
        "manifest_path": str(manifest_path),
    }
