import getpass
import platform
import platform
from activity_client.config import enroll


def main():
    print("Team Activity Monitor device enrollment")
    api = input("Dashboard/API base URL (https://...): ").strip().rstrip("/")
    token = getpass.getpass("One-time pairing token: ").strip()
    name = input("Device name: ").strip() or "Windows PC"
    if not api.startswith("https://") and "localhost" not in api:
        raise SystemExit("Use HTTPS for enrollment outside local development.")
    result = enroll(api, token, name)
    print(f"Device enrolled successfully: {result['device_id']}")
    print("Device credentials were protected with Windows DPAPI.")


if __name__ == "__main__":
    main()
