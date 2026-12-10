import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import asyncio
import getpass
from sqlalchemy import select
from app.db import SessionLocal
from app.models import OwnerAccount
from app.security import hash_password


async def create_owner(email: str, password: str) -> None:
    async with SessionLocal() as db:
        existing = await db.scalar(select(OwnerAccount))
        if existing:
            raise SystemExit("An owner account already exists. Use the documented recovery procedure.")
        db.add(OwnerAccount(email=email.strip().lower(), password_hash=hash_password(password)))
        await db.commit()
    print(f"Owner account created for {email.strip().lower()}")


def main():
    parser = argparse.ArgumentParser(description="Create the one private dashboard owner account.")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    password = getpass.getpass("New owner password (minimum 14 characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        raise SystemExit("Passwords do not match.")
    if len(password) < 14:
        raise SystemExit("Use a password with at least 14 characters.")
    asyncio.run(create_owner(args.email, password))


if __name__ == "__main__":
    main()
