from datetime import datetime, timezone
import logging
from typing import List, Optional
from fastapi import HTTPException, status
from beanie import PydanticObjectId

from app.models.subscription_plan import SubscriptionPlan
from app.models.daily_usage import UserDailyUsage
from app.models.user import User
from app.schemas.subscription import (
    QuotaItem,
    SubscriptionPlanResponse,
    UserUsageSummaryResponse,
)

logger = logging.getLogger(__name__)


class SubscriptionService:
    @staticmethod
    def get_today_str() -> str:
        """Returns today's date formatted as YYYY-MM-DD in UTC."""
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @staticmethod
    def count_tokens(text: str) -> int:
        """Estimates token count using tiktoken if available, or fallback heuristic."""
        if not text:
            return 0
        try:
            import tiktoken
            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(text))
        except Exception:
            return max(1, int(len(text.split()) * 1.3))

    async def get_plan(self, user: User) -> SubscriptionPlan:
        """Fetch the active subscription plan for a user, defaulting to 'free'."""
        plan_code = getattr(user, "subscription_plan", "free") or "free"
        plan = await SubscriptionPlan.find_one(SubscriptionPlan.code == plan_code)
        if not plan:
            # Fall back to free plan if user has unknown plan code
            plan = await SubscriptionPlan.find_one(SubscriptionPlan.code == "free")
        if not plan:
            # If no plan is in DB, return a default object
            plan = SubscriptionPlan(
                name="Free",
                code="free",
                daily_ai_messages_limit=10,
                daily_bill_scans_limit=3,
                daily_transactions_limit=10,
                max_tokens_per_message=1500,
            )
        return plan

    async def get_or_create_daily_usage(
        self, user_id: PydanticObjectId, date_str: Optional[str] = None
    ) -> UserDailyUsage:
        """Retrieves or creates the usage record for the given user and date."""
        target_date = date_str or self.get_today_str()
        usage = await UserDailyUsage.find_one(
            UserDailyUsage.user_id == user_id,
            UserDailyUsage.date == target_date,
        )
        if not usage:
            try:
                usage = UserDailyUsage(
                    user_id=user_id,
                    date=target_date,
                    ai_messages_count=0,
                    bill_scans_count=0,
                    transactions_count=0,
                )
                await usage.insert()
            except Exception:
                # Race condition: someone inserted in parallel, re-fetch
                usage = await UserDailyUsage.find_one(
                    UserDailyUsage.user_id == user_id,
                    UserDailyUsage.date == target_date,
                )
        return usage

    async def check_and_increment_ai_message(self, user: User, message_text: str) -> None:
        """Validates per-message token cap and daily message quota, then increments counter."""
        if getattr(user, "role", "user") == "admin":
            # Admin accounts bypass daily limits
            return

        plan = await self.get_plan(user)

        # 1. Per-message token validation
        tokens = self.count_tokens(message_text)
        if tokens > plan.max_tokens_per_message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Message exceeds maximum allowed token limit for your plan "
                    f"({tokens} tokens > {plan.max_tokens_per_message} max allowed on '{plan.name}'). "
                    f"Please shorten your prompt or upgrade your subscription plan."
                ),
            )

        # 2. Daily count validation
        today = self.get_today_str()
        usage = await self.get_or_create_daily_usage(user.id, today)
        if usage.ai_messages_count >= plan.daily_ai_messages_limit:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Daily AI chat message limit reached ({usage.ai_messages_count}/{plan.daily_ai_messages_limit}) "
                    f"for your '{plan.name}' subscription plan. Please upgrade to a higher tier or wait until tomorrow."
                ),
            )

        # 3. Increment counter
        usage.ai_messages_count += 1
        usage.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await usage.save()

    async def check_and_increment_bill_scan(self, user: User) -> None:
        """Validates daily bill image extraction quota, then increments counter."""
        if getattr(user, "role", "user") == "admin":
            return

        plan = await self.get_plan(user)
        today = self.get_today_str()
        usage = await self.get_or_create_daily_usage(user.id, today)

        if usage.bill_scans_count >= plan.daily_bill_scans_limit:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Daily bill image extraction limit reached ({usage.bill_scans_count}/{plan.daily_bill_scans_limit}) "
                    f"for your '{plan.name}' subscription plan. Please upgrade to a higher tier or wait until tomorrow."
                ),
            )

        usage.bill_scans_count += 1
        usage.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await usage.save()

    async def check_and_increment_transaction(self, user: User) -> None:
        """Validates daily transaction creation quota, then increments counter."""
        if getattr(user, "role", "user") == "admin":
            return

        plan = await self.get_plan(user)
        today = self.get_today_str()
        usage = await self.get_or_create_daily_usage(user.id, today)

        if usage.transactions_count >= plan.daily_transactions_limit:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Daily transaction limit reached ({usage.transactions_count}/{plan.daily_transactions_limit}) "
                    f"for your '{plan.name}' subscription plan. Please upgrade to a higher tier or wait until tomorrow."
                ),
            )

        usage.transactions_count += 1
        usage.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await usage.save()

    async def get_user_usage_summary(self, user: User) -> UserUsageSummaryResponse:
        """Returns the current day's usage statistics and remaining quota for the user."""
        plan = await self.get_plan(user)
        today = self.get_today_str()
        usage = await self.get_or_create_daily_usage(user.id, today)

        is_admin = getattr(user, "role", "user") == "admin"

        ai_limit = 999999 if is_admin else plan.daily_ai_messages_limit
        bill_limit = 999999 if is_admin else plan.daily_bill_scans_limit
        tx_limit = 999999 if is_admin else plan.daily_transactions_limit

        return UserUsageSummaryResponse(
            date=today,
            plan_code=plan.code,
            plan_name=plan.name,
            max_tokens_per_message=plan.max_tokens_per_message,
            ai_messages=QuotaItem(
                used=usage.ai_messages_count,
                limit=ai_limit,
                remaining=max(0, ai_limit - usage.ai_messages_count),
            ),
            bill_scans=QuotaItem(
                used=usage.bill_scans_count,
                limit=bill_limit,
                remaining=max(0, bill_limit - usage.bill_scans_count),
            ),
            transactions=QuotaItem(
                used=usage.transactions_count,
                limit=tx_limit,
                remaining=max(0, tx_limit - usage.transactions_count),
            ),
        )

    async def list_active_plans(self) -> List[SubscriptionPlanResponse]:
        """List all active subscription plans available."""
        plans = await SubscriptionPlan.find(SubscriptionPlan.is_active == True).to_list()
        return [
            SubscriptionPlanResponse(
                id=str(p.id),
                name=p.name,
                code=p.code,
                description=p.description,
                daily_ai_messages_limit=p.daily_ai_messages_limit,
                daily_bill_scans_limit=p.daily_bill_scans_limit,
                daily_transactions_limit=p.daily_transactions_limit,
                max_tokens_per_message=p.max_tokens_per_message,
                price=p.price,
                is_active=p.is_active,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
            for p in plans
        ]


subscription_service = SubscriptionService()
