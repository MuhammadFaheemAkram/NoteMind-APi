"""
Give somebody a new password who forgot it. There is no email service, so this is the only way.
Every login of that user ends, and the notes stay.

    python -m scripts.set_password friend@example.com
"""

import argparse
import asyncio
import secrets

from app.core.database import SessionLocal, engine
from app.services.auth_service import AuthService


async def main(email: str) -> None:
    password = secrets.token_urlsafe(9)
    async with SessionLocal() as db:
        found = await AuthService(db).set_password(email.strip().lower(), password)
    await engine.dispose()
    print(f"The new password: {password}" if found else "Nobody has this email.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    asyncio.run(main(parser.parse_args().email))
