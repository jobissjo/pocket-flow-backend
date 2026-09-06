import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pymongo import AsyncMongoClient
from app.core.config import settings
from app.core.database import init_db
from app.models.user import User
from app.models.subscription_plan import SubscriptionPlan


async def migrate_users():
    print(f"Connecting to MongoDB database: '{settings.DATABASE_NAME}'...")
    client = AsyncMongoClient(settings.MONGODB_URL)
    await init_db(client)

    db = client[settings.DATABASE_NAME]
    users_collection = db["users"]

    # 1. Migrate users missing 'role' or with null role
    role_result = await users_collection.update_many(
        {"$or": [{"role": {"$exists": False}}, {"role": None}, {"role": ""}]},
        {"$set": {"role": "user"}},
    )
    print(f"Updated {role_result.modified_count} users to role='user'.")

    # 2. Migrate users missing 'subscription_plan' or with null subscription_plan
    plan_result = await users_collection.update_many(
        {"$or": [{"subscription_plan": {"$exists": False}}, {"subscription_plan": None}, {"subscription_plan": ""}]},
        {"$set": {"subscription_plan": "free"}},
    )
    print(f"Updated {plan_result.modified_count} users to subscription_plan='free'.")

    # 3. Print overall status
    total_users = await User.count()
    admin_users = await User.find(User.role == "admin").count()
    regular_users = await User.find(User.role == "user").count()

    print("\n" + "=" * 45)
    print("MIGRATION SUMMARY")
    print(f"Total users in database:     {total_users}")
    print(f"Users with role='admin':     {admin_users}")
    print(f"Users with role='user':      {regular_users}")
    print("=" * 45 + "\n")

    res = client.close()
    if asyncio.iscoroutine(res):
        await res


if __name__ == "__main__":
    asyncio.run(migrate_users())
