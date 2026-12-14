from sqlalchemy import LargeBinary

from app.db import Base
from app import models  # noqa: F401
from app.models import Screenshot


def test_expected_tables_are_registered():
    expected = {
        "owner_account", "web_sessions", "devices", "device_enrollment_tokens",
        "screenshots", "activity_events", "device_commands", "audit_events",
    }
    assert expected.issubset(set(Base.metadata.tables))


def test_screenshot_image_columns_are_binary():
    assert isinstance(Screenshot.__table__.c.image_data.type, LargeBinary)
    assert isinstance(Screenshot.__table__.c.thumbnail_data.type, LargeBinary)
