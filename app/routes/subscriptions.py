from typing import List
from fastapi import APIRouter, Depends, status

from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.subscription import (
    SubscriptionPlanResponse,
    UserUsageSummaryResponse,
)
from app.services.subscription import subscription_service

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


@router.get(
    "/plans",
    response_model=List[SubscriptionPlanResponse],
    status_code=status.HTTP_200_OK,
    summary="List available subscription plans",
    description="Returns all active subscription plans with their respective daily quotas, features, and token limits.",
)
async def list_plans() -> List[SubscriptionPlanResponse]:
    return await subscription_service.list_active_plans()


@router.get(
    "/me/usage",
    response_model=UserUsageSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user's daily usage quota",
    description="Returns today's usage statistics, active plan details, and remaining daily limits for the authenticated user.",
)
async def get_my_usage(
    current_user: User = Depends(get_current_user),
) -> UserUsageSummaryResponse:
    return await subscription_service.get_user_usage_summary(current_user)
