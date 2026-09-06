from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from beanie.operators import RegEx

from app.core.dependencies import require_admin
from app.models.user import User
from app.schemas.user import UserResponse
from app.schemas.subscription import (
    PlanUpgradeRequestResponse,
    AdminSubscriptionUpdate,
    AdminApproveRequest,
    AdminRejectRequest,
)
from app.services.user import user_service
from app.services.subscription import subscription_service

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(require_admin)],
)


@router.get(
    "/users",
    response_model=List[UserResponse],
    summary="List all users with search and filters (Admin)",
)
async def list_all_users(
    search: Optional[str] = Query(None, description="Search by name or email"),
    role: Optional[str] = Query(None, description="Filter by role: user, admin"),
    plan: Optional[str] = Query(None, description="Filter by subscription_plan: free, basic, premium"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
) -> List[UserResponse]:
    conditions = []
    if search:
        s = search.strip()
        conditions.append({
            "$or": [
                {"full_name": {"$regex": s, "$options": "i"}},
                {"email": {"$regex": s, "$options": "i"}},
            ]
        })
    if role:
        conditions.append({"role": role})
    if plan:
        conditions.append({"subscription_plan": plan})

    if conditions:
        query = {"$and": conditions}
        users = await User.find(query).skip(skip).limit(limit).to_list()
    else:
        users = await User.find_all().skip(skip).limit(limit).to_list()

    return [user_service.get_profile(u) for u in users]


@router.patch(
    "/users/{user_id}/subscription",
    response_model=UserResponse,
    summary="Update a user's subscription plan and validity dates (Admin)",
)
async def update_user_subscription(
    user_id: str,
    data: AdminSubscriptionUpdate,
) -> UserResponse:
    updated_user = await subscription_service.admin_update_user_subscription(user_id, data)
    return user_service.get_profile(updated_user)


@router.get(
    "/plan-requests",
    response_model=List[PlanUpgradeRequestResponse],
    summary="List plan upgrade requests (Admin)",
)
async def list_plan_requests(
    status_filter: Optional[str] = Query(None, alias="status"),
) -> List[PlanUpgradeRequestResponse]:
    return await subscription_service.list_all_requests(status_filter)


@router.post(
    "/plan-requests/{request_id}/approve",
    response_model=PlanUpgradeRequestResponse,
    summary="Approve a plan upgrade request (Admin)",
)
async def approve_plan_request(
    request_id: str,
    data: AdminApproveRequest,
) -> PlanUpgradeRequestResponse:
    return await subscription_service.approve_request(request_id, data)


@router.post(
    "/plan-requests/{request_id}/reject",
    response_model=PlanUpgradeRequestResponse,
    summary="Reject a plan upgrade request (Admin)",
)
async def reject_plan_request(
    request_id: str,
    data: AdminRejectRequest,
) -> PlanUpgradeRequestResponse:
    return await subscription_service.reject_request(request_id, data)
