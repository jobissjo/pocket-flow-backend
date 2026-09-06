import logging
from typing import Optional
from beanie import PydanticObjectId
from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette_admin.auth import AdminUser, AuthProvider
from starlette_admin.contrib.beanie import Admin, ModelView
from starlette_admin.exceptions import LoginFailed

from app.core.config import settings
from app.core.security import verify_password
from app.models.account import Account
from app.models.category import Category
from app.models.credit_card import CreditCard
from app.models.daily_usage import UserDailyUsage
from app.models.emi import EMI
from app.models.monthly_plan import MonthlyPlan
from app.models.subscription_plan import SubscriptionPlan
from app.models.transaction import Transaction
from app.models.transaction_import import TransactionImport
from app.models.user import User

logger = logging.getLogger("pocketflow.admin")


class AdminAuth(AuthProvider):
    """
    Session-based authentication provider for the administration dashboard.
    Restricts access exclusively to active users with role == 'admin'.
    """

    async def login(
        self,
        username: str,
        password: str,
        remember_me: bool,
        request: Request,
    ) -> Optional[Response]:
        clean_email = username.strip().lower()
        user = await User.find_one(User.email == clean_email)

        if not user or not user.hashed_password:
            raise LoginFailed("Invalid email or password.")

        if not verify_password(password, user.hashed_password):
            raise LoginFailed("Invalid email or password.")

        if not user.is_active:
            raise LoginFailed("Account is inactive or unverified.")

        if getattr(user, "role", "user") != "admin":
            logger.warning(f"Unauthorized admin access attempt by: {user.email}")
            raise LoginFailed("Forbidden: Admin privileges required.")

        request.session["admin_user_id"] = str(user.id)
        request.session["admin_email"] = user.email
        logger.info(f"Admin user logged in: {user.email}")
        return None

    async def authenticate(self, request: Request) -> Optional[AdminUser]:
        admin_user_id = request.session.get("admin_user_id")
        if not admin_user_id:
            return None

        try:
            oid = PydanticObjectId(admin_user_id)
            user = await User.get(oid)
            if user and user.is_active and getattr(user, "role", "user") == "admin":
                return AdminUser(
                    username=user.full_name or user.email,
                    photo_url=user.avatar_url,
                )
        except Exception as e:
            logger.error(f"Error authenticating admin session: {e}")

        # Invalid or expired session
        request.session.clear()
        return None

    async def logout(self, request: Request, response: Response) -> Response:
        request.session.clear()
        return RedirectResponse(
            url=request.url_for(f"{request.app.state.admin_route_name}:login"),
            status_code=303,
        )


class UserAdminView(ModelView):
    exclude_fields_from_list = ["hashed_password", "otp", "otp_expires_at"]
    exclude_fields_from_detail = ["hashed_password", "otp", "otp_expires_at"]
    searchable_fields = ["email", "full_name", "mobile", "role"]
    sortable_fields = ["email", "full_name", "role", "subscription_plan", "created_at"]


class SubscriptionPlanAdminView(ModelView):
    searchable_fields = ["name", "code"]
    sortable_fields = [
        "name",
        "code",
        "price",
        "daily_ai_messages_limit",
        "daily_bill_scans_limit",
        "daily_transactions_limit",
    ]


class UserDailyUsageAdminView(ModelView):
    searchable_fields = ["date"]
    sortable_fields = [
        "date",
        "ai_messages_count",
        "bill_scans_count",
        "transactions_count",
    ]


class TransactionAdminView(ModelView):
    searchable_fields = ["title"]
    sortable_fields = ["date", "amount", "title", "created_at"]


class CategoryAdminView(ModelView):
    searchable_fields = ["name"]
    sortable_fields = ["name", "type", "is_system"]


def setup_admin(app: FastAPI) -> Admin:
    """Configures and mounts the administrative dashboard at /sqladmin."""
    admin = Admin(
        title="PocketFlow Admin",
        base_url="/sqladmin",
        auth_provider=AdminAuth(),
        secret_key=settings.SECRET_KEY,
    )

    # Register admin views
    admin.add_view(UserAdminView(User, icon="fa fa-users", display_name="Users"))
    admin.add_view(SubscriptionPlanAdminView(SubscriptionPlan, icon="fa fa-tags", display_name="Subscription Plans"))
    admin.add_view(UserDailyUsageAdminView(UserDailyUsage, icon="fa fa-chart-bar", display_name="Daily Usages"))
    admin.add_view(TransactionAdminView(Transaction, icon="fa fa-exchange-alt", display_name="Transactions"))
    admin.add_view(CategoryAdminView(Category, icon="fa fa-folder", display_name="Categories"))
    admin.add_view(ModelView(Account, icon="fa fa-university", display_name="Accounts"))
    admin.add_view(ModelView(CreditCard, icon="fa fa-credit-card", display_name="Credit Cards"))
    admin.add_view(ModelView(EMI, icon="fa fa-calendar-check", display_name="EMIs"))
    admin.add_view(ModelView(MonthlyPlan, icon="fa fa-calendar-alt", display_name="Monthly Plans"))
    admin.add_view(ModelView(TransactionImport, icon="fa fa-file-invoice", display_name="Transaction Imports"))

    admin.mount_to(app)
    logger.info("Mounted Starlette-Admin at /sqladmin")
    return admin
