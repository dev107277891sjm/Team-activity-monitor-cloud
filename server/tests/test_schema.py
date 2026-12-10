from app.db import Base
from app import models  # noqa: F401


def test_expected_tables_are_registered():
    expected = {
        "owner_account", "web_sessions", "devices", "device_enrollment_tokens",
        "screenshots", "activity_events", "device_commands", "audit_events",
    }
    assert expected.issubset(set(Base.metadata.tables))
