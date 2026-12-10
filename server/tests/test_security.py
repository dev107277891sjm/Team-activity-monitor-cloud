from app.security import digest, hash_password, verify_password


def test_password_hash_roundtrip():
    raw = "correct-horse-battery-staple-2026"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(raw, hashed)
    assert not verify_password("wrong-password", hashed)


def test_token_digest_is_stable_and_one_way():
    token = "a-random-device-token"
    assert digest(token) == digest(token)
    assert digest(token) != token
