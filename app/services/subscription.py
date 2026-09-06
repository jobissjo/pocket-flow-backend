import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from fastapi import HTTPException, status
from beanie import PydanticObjectId

from app.models.user import User
from app.models.subscription_plan import SubscriptionPlan
from app.models.daily_usage import UserDailyUsage
from app.models.plan_request import PlanUpgradeRequest
from app.schemas.subscription import (
    SubscriptionPlanResponse,
    UserUsageSummaryResponse,
    QuotaItem,
    PlanUpgradeRequestCreate,
    PlanUpgradeRequestResponse,
    AdminSubscriptionUpdate,
    AdminApproveRequest,
    AdminRejectRequest,
)
from app.services.email import email_service

logger = logging.getLogger(__name__)


class SubscriptionService:
    def get_today_str(self) -> str:
        """Returns today's date in YYYY-MM-DD UTC format."""
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def count_tokens(self, text: str) -> int:
        """Estimates token count for a text string."""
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

        # Check date range validity for non-free tiers
        if plan_code != "free":
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            start_date = getattr(user, "subscription_start_date", None)
            end_date = getattr(user, "subscription_end_date", None)
            if start_date and now < start_date:
                plan_code = "free"
            elif end_date and now > end_date:
                plan_code = "free"

        plan = await SubscriptionPlan.find_one(SubscriptionPlan.code == plan_code)
        if not plan:
            plan = await SubscriptionPlan.find_one(SubscriptionPlan.code == "free")
        if not plan:
            plan = SubscriptionPlan(
                name="Free",
                code="free",
                daily_ai_messages_limit=10,
                daily_bill_scans_limit=3,
                daily_transactions_limit=10,
                max_tokens_per_message=1500,
                price=0.0,
                currency="INR",
            )
        return plan

    async def get_or_create_daily_usage(
        self, user_id: PydanticObjectId, date_str: Optional[str] = None
    ) -> UserDailyUsage:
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
                usage = await UserDailyUsage.find_one(
                    UserDailyUsage.user_id == user_id,
                    UserDailyUsage.date == target_date,
                )
        return usage

    async def check_and_increment_ai_message(self, user: User, message_text: str) -> None:
        if getattr(user, "role", "user") == "admin":
            return

        plan = await self.get_plan(user)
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

        usage.ai_messages_count += 1
        usage.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await usage.save()

    async def check_and_increment_bill_scan(self, user: User) -> None:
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
                currency=getattr(p, "currency", "INR") or "INR",
                is_active=p.is_active,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
            for p in plans
        ]

    # --- Upgrade Requests and Admin Management ---

    async def create_upgrade_request(
        self, user: User, data: PlanUpgradeRequestCreate
    ) -> PlanUpgradeRequestResponse:
        code = data.requested_plan.lower().strip()
        if code not in ["basic", "premium"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid plan requested. Choose 'basic' or 'premium'.",
            )

        amount = 100.0 if code == "basic" else 250.0

        # Close/supersede any prior pending request
        existing_pending = await PlanUpgradeRequest.find(
            PlanUpgradeRequest.user_id == user.id,
            PlanUpgradeRequest.status == "pending",
        ).to_list()
        for old_req in existing_pending:
            old_req.status = "superseded"
            old_req.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            await old_req.save()

        new_req = PlanUpgradeRequest(
            user_id=user.id,
            user_email=user.email,
            user_name=user.full_name,
            requested_plan=code,
            amount_inr=amount,
            notes=data.notes,
            status="pending",
        )
        await new_req.insert()

        # Send notification email to all active admins
        try:
            admins = await User.find(User.role == "admin", User.is_active == True).to_list()
            for admin in admins:
                asyncio.create_task(
                    email_service.send_plan_upgrade_request_to_admin(
                        admin_email=admin.email,
                        user_name=user.full_name,
                        user_email=user.email,
                        requested_plan=code,
                        price_inr=amount,
                        notes=data.notes,
                    )
                )
        except Exception as e:
            logger.error(f"Failed to dispatch admin upgrade notification emails: {e}")

        return PlanUpgradeRequestResponse(
            id=str(new_req.id),
            user_id=str(new_req.user_id),
            user_email=new_req.user_email,
            user_name=new_req.user_name,
            requested_plan=new_req.requested_plan,
            amount_inr=new_req.amount_inr,
            notes=new_req.notes,
            status=new_req.status,
            admin_notes=new_req.admin_notes,
            created_at=new_req.created_at,
            updated_at=new_req.updated_at,
        )

    async def get_user_pending_request(self, user: User) -> Optional[PlanUpgradeRequestResponse]:
        req = await PlanUpgradeRequest.find_one(
            PlanUpgradeRequest.user_id == user.id,
            PlanUpgradeRequest.status == "pending",
        )
        if not req:
            return None
        return PlanUpgradeRequestResponse(
            id=str(req.id),
            user_id=str(req.user_id),
            user_email=req.user_email,
            user_name=req.user_name,
            requested_plan=req.requested_plan,
            amount_inr=req.amount_inr,
            notes=req.notes,
            status=req.status,
            admin_notes=req.admin_notes,
            created_at=req.created_at,
            updated_at=req.updated_at,
        )

    async def list_all_requests(
        self, status_filter: Optional[str] = None
    ) -> List[PlanUpgradeRequestResponse]:
        query = {}
        if status_filter:
            query = PlanUpgradeRequest.status == status_filter
            requests = await PlanUpgradeRequest.find(query).sort(-PlanUpgradeRequest.created_at).to_list()
        else:
            requests = await PlanUpgradeRequest.find().sort(-PlanUpgradeRequest.created_at).to_list()

        return [
            PlanUpgradeRequestResponse(
                id=str(r.id),
                user_id=str(r.user_id),
                user_email=r.user_email,
                user_name=r.user_name,
                requested_plan=r.requested_plan,
                amount_inr=r.amount_inr,
                notes=r.notes,
                status=r.status,
                admin_notes=r.admin_notes,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in requests
        ]

    async def approve_request(
        self, request_id: str, data: AdminApproveRequest
    ) -> PlanUpgradeRequestResponse:
        try:
            req_oid = PydanticObjectId(request_id)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid request ID format.")

        req = await PlanUpgradeRequest.get(req_oid)
        if not req:
            raise HTTPException(status_code=404, detail="Upgrade request not found.")

        target_user = await User.get(req.user_id)
        if not target_user:
            raise HTTPException(status_code=404, detail="User belonging to request not found.")

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        start_date = data.subscription_start_date or now
        end_date = data.subscription_end_date or (start_date + timedelta(days=30))

        # Update User
        target_user.subscription_plan = req.requested_plan
        target_user.subscription_start_date = start_date
        target_user.subscription_end_date = end_date
        target_user.updated_at = now
        await target_user.save()

        # Update Request
        req.status = "approved"
        req.admin_notes = data.admin_notes
        req.updated_at = now
        await req.save()

        return PlanUpgradeRequestResponse(
            id=str(req.id),
            user_id=str(req.user_id),
            user_email=req.user_email,
            user_name=req.user_name,
            requested_plan=req.requested_plan,
            amount_inr=req.amount_inr,
            notes=req.notes,
            status=req.status,
            admin_notes=req.admin_notes,
            created_at=req.created_at,
            updated_at=req.updated_at,
        )

    async def reject_request(
        self, request_id: str, data: AdminRejectRequest
    ) -> PlanUpgradeRequestResponse:
        try:
            req_oid = PydanticObjectId(request_id)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid request ID format.")

        req = await PlanUpgradeRequest.get(req_oid)
        if not req:
            raise HTTPException(status_code=404, detail="Upgrade request not found.")

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        req.status = "rejected"
        req.admin_notes = data.admin_notes
        req.updated_at = now
        await req.save()

        return PlanUpgradeRequestResponse(
            id=str(req.id),
            user_id=str(req.user_id),
            user_email=req.user_email,
            user_name=req.user_name,
            requested_plan=req.requested_plan,
            amount_inr=req.amount_inr,
            notes=req.notes,
            status=req.status,
            admin_notes=req.admin_notes,
            created_at=req.created_at,
            updated_at=req.updated_at,
        )

    async def admin_update_user_subscription(
        self, user_id: str, data: AdminSubscriptionUpdate
    ) -> User:
        try:
            user_oid = PydanticObjectId(user_id)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid user ID format.")

        target_user = await User.get(user_oid)
        if not target_user:
            raise HTTPException(status_code=404, detail="User not found.")

        plan_code = data.subscription_plan.lower().strip()
        target_user.subscription_plan = plan_code
        target_user.subscription_start_date = data.subscription_start_date
        target_user.subscription_end_date = data.subscription_end_date
        target_user.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await target_user.save()
        return target_user


subscription_service = SubscriptionService()
