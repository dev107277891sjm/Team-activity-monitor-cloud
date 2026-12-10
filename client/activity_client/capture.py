import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from PIL import Image
import mss
from activity_client.paths import data_root
from activity_client.crypto import load_or_create_fernet_key, encrypt_bytes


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
    original_format = "WEBP"
    original_mime = "image/webp"
    original = BytesIO()
    try:
        image.save(original, format="WEBP", lossless=True, method=4)
    except Exception:
        original = BytesIO()
        image.save(original, format="PNG", optimize=False)
        original_format, original_mime = "PNG", "image/png"
    original_bytes = original.getvalue()

    thumbnail_image = image.copy()
    thumbnail_image.thumbnail((1600, 900), Image.Resampling.LANCZOS)
    thumbnail = BytesIO()
    thumbnail_image.save(thumbnail, format="WEBP", quality=78, method=4)
    thumbnail_bytes = thumbnail.getvalue()

    screenshot_id = str(uuid.uuid4())
    root = data_root()
    key = load_or_create_fernet_key(root / "spool.key.dpapi")
    original_path = root / "spool" / f"{screenshot_id}.original.enc"
    thumbnail_path = root / "spool" / f"{screenshot_id}.thumb.enc"
    original_path.write_bytes(encrypt_bytes(original_bytes, key))
    thumbnail_path.write_bytes(encrypt_bytes(thumbnail_bytes, key))
    return {
        "id": screenshot_id,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "original_path": str(original_path),
        "thumbnail_path": str(thumbnail_path),
        "sha256": hashlib.sha256(original_bytes).hexdigest(),
        "thumbnail_sha256": hashlib.sha256(thumbnail_bytes).hexdigest(),
        "file_size": len(original_bytes),
        "thumbnail_size": len(thumbnail_bytes),
        "width": image.width, "height": image.height,
        "monitor_layout": json.dumps({"virtual": virtual, "monitors": layout}),
        "content_type": original_mime,
        "thumbnail_content_type": "image/webp",
    }
