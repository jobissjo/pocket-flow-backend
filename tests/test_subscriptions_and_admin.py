import pytest
from starlette.requests import Request
from starlette_admin.exceptions import LoginFailed

from app.core.admin import AdminAuth
from app.core.security import get_password_hash
from app.models.subscription_plan import SubscriptionPlan
from app.models.user import User
from app.models.daily_usage import UserDailyUsage
from app.models.category import Category
from app.models.account import Account, AccountType
from app.schemas.transaction import TransactionCreate
from app.services.subscription import subscription_service
from app.services.transaction import transaction_service
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_subscription_plans_seeded():
    """Verify that default plans (Free, Basic, Premium) exist with proper limits."""
    free = await SubscriptionPlan.find_one(SubscriptionPlan.code == "free")
    basic = await SubscriptionPlan.find_one(SubscriptionPlan.code == "basic")
    premium = await SubscriptionPlan.find_one(SubscriptionPlan.code == "premium")

    assert free is not None
    assert free.daily_ai_messages_limit == 10
    assert free.daily_bill_scans_limit == 3
    assert free.daily_transactions_limit == 10
    assert free.max_tokens_per_message == 1500

    assert basic is not None
    assert basic.daily_ai_messages_limit == 25
    assert basic.daily_bill_scans_limit == 10
    assert basic.daily_transactions_limit == 25
    assert basic.max_tokens_per_message == 3000

    assert premium is not None
    assert premium.daily_ai_messages_limit == 100
    assert premium.daily_bill_scans_limit == 25
    assert premium.daily_transactions_limit == 50
    assert premium.max_tokens_per_message == 6000


@pytest.mark.asyncio
async def test_user_defaults():
    """Verify that a newly created user defaults to role='user' and subscription_plan='free'."""
    user = User(
        email="newuser@example.com",
        full_name="New User",
        is_active=True,
    )
    await user.insert()

    fetched = await User.get(user.id)
    assert fetched.role == "user"
    assert fetched.subscription_plan == "free"


@pytest.mark.asyncio
async def test_ai_message_token_limit():
    """Verify that an AI prompt exceeding plan token cap is rejected with 400."""
    user = User(
        email="tokenuser@example.com",
        full_name="Token User",
        is_active=True,
        subscription_plan="free",
    )
    await user.insert()

    # Free plan max_tokens_per_message is 1500
    huge_message = "financial analysis " * 2000

    with pytest.raises(HTTPException) as exc_info:
        await subscription_service.check_and_increment_ai_message(user, huge_message)

    assert exc_info.value.status_code == 400
    assert "exceeds maximum allowed token limit" in exc_info.value.detail


@pytest.mark.asyncio
async def test_ai_message_daily_quota():
    """Verify that a user on Free plan cannot exceed 10 AI chat messages in a day."""
    user = User(
        email="chatquota@example.com",
        full_name="Chat Quota User",
        is_active=True,
        subscription_plan="free",
    )
    await user.insert()

    # 10 calls should succeed
    for i in range(10):
        await subscription_service.check_and_increment_ai_message(user, f"Query {i}")

    # 11th call should fail
    with pytest.raises(HTTPException) as exc_info:
        await subscription_service.check_and_increment_ai_message(user, "Query 11")

    assert exc_info.value.status_code == 403
    assert "Daily AI chat message limit reached" in exc_info.value.detail


@pytest.mark.asyncio
async def test_bill_scan_daily_quota():
    """Verify that a user on Free plan cannot exceed 3 bill scans in a day."""
    user = User(
        email="billquota@example.com",
        full_name="Bill Quota User",
        is_active=True,
        subscription_plan="free",
    )
    await user.insert()

    # 3 scans should succeed
    for _ in range(3):
        await subscription_service.check_and_increment_bill_scan(user)

    # 4th scan should fail
    with pytest.raises(HTTPException) as exc_info:
        await subscription_service.check_and_increment_bill_scan(user)

    assert exc_info.value.status_code == 403
    assert "Daily bill image extraction limit reached" in exc_info.value.detail


@pytest.mark.asyncio
async def test_transaction_daily_quota():
    """Verify that a user on Free plan cannot exceed 10 transactions in a day."""
    user = User(
        email="txquota@example.com",
        full_name="Tx Quota User",
        is_active=True,
        subscription_plan="free",
    )
    await user.insert()

    for _ in range(10):
        await subscription_service.check_and_increment_transaction(user)

    with pytest.raises(HTTPException) as exc_info:
        await subscription_service.check_and_increment_transaction(user)

    assert exc_info.value.status_code == 403
    assert "Daily transaction limit reached" in exc_info.value.detail


@pytest.mark.asyncio
async def test_admin_bypasses_quotas():
    """Verify that admin accounts bypass all quota limits."""
    admin_user = User(
        email="adminuser@example.com",
        full_name="Admin User",
        role="admin",
        subscription_plan="free",  # even on free plan, admin role bypasses
        is_active=True,
    )
    await admin_user.insert()

    # Perform 15 AI chats (free limit is 10)
    for i in range(15):
        await subscription_service.check_and_increment_ai_message(admin_user, f"Admin message {i}")

    # Perform 5 bill scans (free limit is 3)
    for _ in range(5):
        await subscription_service.check_and_increment_bill_scan(admin_user)

    # Perform 15 transactions (free limit is 10)
    for _ in range(15):
        await subscription_service.check_and_increment_transaction(admin_user)


@pytest.mark.asyncio
async def test_admin_auth_provider():
    """Verify that AdminAuth only permits active admin accounts to log in."""
    auth_provider = AdminAuth()

    # Create admin user
    admin_user = User(
        email="superadmin@example.com",
        hashed_password=get_password_hash("SecretPass123!"),
        role="admin",
        is_active=True,
        full_name="Super Admin",
    )
    await admin_user.insert()

    # Create normal user
    normal_user = User(
        email="regular@example.com",
        hashed_password=get_password_hash("SecretPass123!"),
        role="user",
        is_active=True,
        full_name="Regular User",
    )
    await normal_user.insert()

    class MockRequest:
        def __init__(self):
            self.session = {}

    # 1. Normal user login attempt should fail
    req_normal = MockRequest()
    with pytest.raises(LoginFailed) as exc_normal:
        await auth_provider.login("regular@example.com", "SecretPass123!", False, req_normal)
    assert "Admin privileges required" in str(exc_normal.value)

    # 2. Wrong password for admin should fail
    req_wrong = MockRequest()
    with pytest.raises(LoginFailed) as exc_wrong:
        await auth_provider.login("superadmin@example.com", "WrongPassword", False, req_wrong)
    assert "Invalid email or password" in str(exc_wrong.value)

    # 3. Successful admin login
    req_admin = MockRequest()
    await auth_provider.login("superadmin@example.com", "SecretPass123!", False, req_admin)
    assert req_admin.session.get("admin_user_id") == str(admin_user.id)

    # 4. Authenticate session
    admin_user_obj = await auth_provider.authenticate(req_admin)
    assert admin_user_obj is not None
    assert admin_user_obj.username == "Super Admin"


@pytest.mark.asyncio
async def test_subscription_api_endpoints(client):
    """Verify public plans endpoint and authenticated usage endpoint."""
    # 1. List plans
    resp = await client.get("/api/subscriptions/plans")
    assert resp.status_code == 200
    plans = resp.json()
    assert len(plans) >= 3
    plan_codes = [p["code"] for p in plans]
    assert "free" in plan_codes
    assert "basic" in plan_codes
    assert "premium" in plan_codes

    # 2. Get user usage
    # Register/login user
    reg_resp = await client.post(
        "/api/auth/register",
        json={
            "email": "usageapi@example.com",
            "password": "Password123!",
            "full_name": "Usage API User",
        },
    )
    assert reg_resp.status_code == 201

    # Activate user
    db_user = await User.find_one(User.email == "usageapi@example.com")
    db_user.is_active = True
    await db_user.save()

    # Login to get token
    login_resp = await client.post(
        "/api/auth/login",
        json={"email": "usageapi@example.com", "password": "Password123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    usage_resp = await client.get(
        "/api/subscriptions/me/usage",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert usage_resp.status_code == 200
    usage_data = usage_resp.json()
    assert usage_data["plan_code"] == "free"
    assert usage_data["ai_messages"]["limit"] == 10
    assert usage_data["ai_messages"]["remaining"] == 10
    assert usage_data["bill_scans"]["limit"] == 3
    assert usage_data["transactions"]["limit"] == 10


@pytest.mark.asyncio
async def test_sqladmin_login_page(client):
    """Verify that /sqladmin/login route loads properly."""
    resp = await client.get("/sqladmin/login")
    assert resp.status_code == 200
    assert "PocketFlow Admin" in resp.text
