from datetime import datetime
from pydantic import BaseModel, Field


class EnrollRequest(BaseModel):
    pairing_token: str
    device_name: str = Field(min_length=1, max_length=200)
    install_id: str = Field(min_length=8, max_length=100)
    os_version: str = "Windows 10/11"
    client_version: str = "0.1.0"


class PrepareUploadRequest(BaseModel):
    screenshot_id: str
    captured_at: datetime
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    thumbnail_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    content_md5: str = Field(pattern=r"^[A-Za-z0-9+/]{22}==$")
    thumbnail_content_md5: str = Field(pattern=r"^[A-Za-z0-9+/]{22}==$")
    file_size: int = Field(gt=0)
    thumbnail_size: int = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    monitor_layout: dict = Field(default_factory=dict)
    content_type: str = "image/webp"
    thumbnail_content_type: str = "image/webp"


class FinalizeRequest(BaseModel):
    sha256: str
    thumbnail_sha256: str


class EventItem(BaseModel):
    id: str
    event_type: str = Field(min_length=1, max_length=80)
    occurred_at: datetime
    details: dict = Field(default_factory=dict)


class EventBatch(BaseModel):
    events: list[EventItem] = Field(max_length=500)


class CommandAck(BaseModel):
    status: str
    result: str | None = None
