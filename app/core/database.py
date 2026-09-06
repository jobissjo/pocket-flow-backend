import logging
from beanie import init_beanie
from pymongo import AsyncMongoClient

from app.core.config import settings
from app.models.user import User
from app.models.account import Account
from app.models.credit_card import CreditCard
from app.models.category import Category, CategoryType
from app.models.transaction import Transaction
from app.models.emi import EMI
from app.models.transaction_import import TransactionImport
from app.models.monthly_plan import MonthlyPlan
from app.models.subscription_plan import SubscriptionPlan
from app.models.daily_usage import UserDailyUsage
from app.models.plan_request import PlanUpgradeRequest

logger = logging.getLogger(__name__)

# Default subscription plans to seed (INR)
DEFAULT_SUBSCRIPTION_PLANS = [
    {
        "name": "Free",
        "code": "free",
        "description": "Free starter tier with essential personal finance features.",
        "daily_ai_messages_limit": 10,
        "daily_bill_scans_limit": 3,
        "daily_transactions_limit": 10,
        "max_tokens_per_message": 1500,
        "price": 0.0,
        "currency": "INR",
        "is_active": True,
    },
    {
        "name": "Basic",
        "code": "basic",
        "description": "Basic tier for regular personal finance tracking.",
        "daily_ai_messages_limit": 25,
        "daily_bill_scans_limit": 10,
        "daily_transactions_limit": 25,
        "max_tokens_per_message": 3000,
        "price": 100.0,
        "currency": "INR",
        "is_active": True,
    },
    {
        "name": "Premium",
        "code": "premium",
        "description": "Power user tier with generous limits and priority capabilities.",
        "daily_ai_messages_limit": 100,
        "daily_bill_scans_limit": 25,
        "daily_transactions_limit": 50,
        "max_tokens_per_message": 6000,
        "price": 250.0,
        "currency": "INR",
        "is_active": True,
    },
]

# Default system categories to seed
DEFAULT_SYSTEM_CATEGORIES = [
    {"name": "Food & Dining", "type": CategoryType.EXPENSE, "icon": "utensils", "is_system": True},
    {"name": "Shopping", "type": CategoryType.EXPENSE, "icon": "shopping-bag", "is_system": True},
    {"name": "Housing & Rent", "type": CategoryType.EXPENSE, "icon": "home", "is_system": True},
    {"name": "Transportation", "type": CategoryType.EXPENSE, "icon": "car", "is_system": True},
    {"name": "Utilities & Bills", "type": CategoryType.EXPENSE, "icon": "zap", "is_system": True},
    {"name": "Entertainment", "type": CategoryType.EXPENSE, "icon": "film", "is_system": True},
    {"name": "Health & Medical", "type": CategoryType.EXPENSE, "icon": "activity", "is_system": True},
    {"name": "Education", "type": CategoryType.EXPENSE, "icon": "book-open", "is_system": True},
    {"name": "EMI & Loans", "type": CategoryType.EXPENSE, "icon": "credit-card", "is_system": True},
    {"name": "Personal Care", "type": CategoryType.EXPENSE, "icon": "smile", "is_system": True},
    {"name": "Groceries", "type": CategoryType.EXPENSE, "icon": "shopping-cart", "is_system": True},
    {"name": "Travel", "type": CategoryType.EXPENSE, "icon": "plane", "is_system": True},
    {"name": "Other Expense", "type": CategoryType.EXPENSE, "icon": "more-horizontal", "is_system": True},
    {"name": "Salary", "type": CategoryType.INCOME, "icon": "briefcase", "is_system": True},
    {"name": "Freelance", "type": CategoryType.INCOME, "icon": "laptop", "is_system": True},
    {"name": "Investment Returns", "type": CategoryType.INCOME, "icon": "trending-up", "is_system": True},
    {"name": "Rental Income", "type": CategoryType.INCOME, "icon": "key", "is_system": True},
    {"name": "Gifts & Grants", "type": CategoryType.INCOME, "icon": "gift", "is_system": True},
    {"name": "Other Income", "type": CategoryType.INCOME, "icon": "dollar-sign", "is_system": True},
]


async def seed_system_categories() -> None:
    try:
        count = await Category.find(Category.is_system == True).count()
        if count == 0:
            categories_to_insert = [
                Category(**cat) for cat in DEFAULT_SYSTEM_CATEGORIES
            ]
            await Category.insert_many(categories_to_insert)
            logger.info("Successfully seeded default system categories.")
    except Exception as e:
        logger.error(f"Error seeding system categories: {e}")


async def seed_subscription_plans() -> None:
    try:
        for plan_data in DEFAULT_SUBSCRIPTION_PLANS:
            existing = await SubscriptionPlan.find_one(SubscriptionPlan.code == plan_data["code"])
            if not existing:
                plan = SubscriptionPlan(**plan_data)
                await plan.insert()
                logger.info(f"Seeded subscription plan: {plan.name} ({plan.code}) at {plan.price} {plan.currency}")
            else:
                if existing.price != plan_data["price"] or getattr(existing, "currency", "") != "INR":
                    existing.price = plan_data["price"]
                    existing.currency = "INR"
                    await existing.save()
                    logger.info(f"Updated subscription plan price for {existing.name} to {existing.price} INR")
    except Exception as e:
        logger.error(f"Error seeding subscription plans: {e}")


async def init_db(client: AsyncMongoClient = None) -> AsyncMongoClient:
    if client is None:
        client = AsyncMongoClient(settings.MONGODB_URL)

    database = client[settings.DATABASE_NAME]

    await init_beanie(
        database=database,
        document_models=[
            User,
            Account,
            CreditCard,
            Category,
            Transaction,
            EMI,
            TransactionImport,
            MonthlyPlan,
            SubscriptionPlan,
            UserDailyUsage,
            PlanUpgradeRequest,
        ],
    )
    logger.info(f"Connected to MongoDB database: '{settings.DATABASE_NAME}' and initialized Beanie.")

    await seed_system_categories()
    await seed_subscription_plans()

    return client
