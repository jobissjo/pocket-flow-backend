import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pymongo import AsyncMongoClient
from app.core.config import settings
from app.core.database import init_db
from app.core.security import get_password_hash
from app.models.user import User


async def create_or_promote_admin(email: str = "admin@pocketflow.app", password: str = "AdminPass123!"):
    print(f"Connecting to MongoDB database: '{settings.DATABASE_NAME}'...")
    client = AsyncMongoClient(settings.MONGODB_URL)
    await init_db(client)

    clean_email = email.lower().strip()
    user = await User.find_one(User.email == clean_email)

    if user:
        print(f"Found existing user '{clean_email}'. Promoting to role='admin'...")
        user.role = "admin"
        user.is_active = True
        user.hashed_password = get_password_hash(password)
        await user.save()
        print(f"Successfully promoted user '{clean_email}' to admin and updated password.")
    else:
        print(f"Creating new admin user '{clean_email}'...")
        user = User(
            email=clean_email,
            full_name="System Administrator",
            hashed_password=get_password_hash(password),
            role="admin",
            subscription_plan="premium",
            is_active=True,
        )
        await user.insert()
        print(f"Successfully created admin user '{clean_email}'.")

    print("\n" + "=" * 50)
    print("ADMIN CREDENTIALS FOR /sqladmin:")
    print(f"URL:      http://localhost:8000/sqladmin")
    print(f"Username: {clean_email}")
    print(f"Password: {password}")
    print("=" * 50 + "\n")

    res = client.close()
    if asyncio.iscoroutine(res):
        await res


if __name__ == "__main__":
    email = sys.argv[1] if len(sys.argv) > 1 else "admin@pocketflow.app"
    password = sys.argv[2] if len(sys.argv) > 2 else "AdminPass123!"
    asyncio.run(create_or_promote_admin(email, password))
