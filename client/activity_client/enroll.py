import getpass
import platform
from urllib.parse import urlparse
from activity_client.config import enroll


def main():
    print("Team Activity Monitor device enrollment")
    api = input("Dashboard/API base URL (https://...): ").strip().rstrip("/")
    token = getpass.getpass("One-time pairing token: ").strip()
    name = input("Device name: ").strip() or "Windows PC"
    parsed = urlparse(api)
    is_loopback = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not (parsed.scheme == "http" and is_loopback):
        raise SystemExit("Use HTTPS for remote enrollment; HTTP is allowed only for loopback development.")
    result = enroll(api, token, name)
    print(f"Device enrolled successfully: {result['device_id']}")
    print("Device credentials were protected with Windows DPAPI.")


if __name__ == "__main__":
    main()
