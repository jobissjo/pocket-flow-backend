from typing import List, Optional
from fastapi import APIRouter, Depends, status

from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.subscription import (
    SubscriptionPlanResponse,
    UserUsageSummaryResponse,
    PlanUpgradeRequestCreate,
    PlanUpgradeRequestResponse,
)
from app.services.subscription import subscription_service

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


@router.get(
    "/plans",
    response_model=List[SubscriptionPlanResponse],
    status_code=status.HTTP_200_OK,
    summary="List available subscription plans",
)
async def list_plans() -> List[SubscriptionPlanResponse]:
    return await subscription_service.list_active_plans()


@router.get(
    "/me/usage",
    response_model=UserUsageSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user's daily usage quota",
)
async def get_my_usage(
    current_user: User = Depends(get_current_user),
) -> UserUsageSummaryResponse:
    return await subscription_service.get_user_usage_summary(current_user)


@router.post(
    "/request-upgrade",
    response_model=PlanUpgradeRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit user plan upgrade request",
)
async def request_upgrade(
    data: PlanUpgradeRequestCreate,
    current_user: User = Depends(get_current_user),
) -> PlanUpgradeRequestResponse:
    return await subscription_service.create_upgrade_request(current_user, data)


@router.get(
    "/my-request",
    response_model=Optional[PlanUpgradeRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Get current user's active upgrade request",
)
async def get_my_upgrade_request(
    current_user: User = Depends(get_current_user),
) -> Optional[PlanUpgradeRequestResponse]:
    return await subscription_service.get_user_pending_request(current_user)
