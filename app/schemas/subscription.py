from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class SubscriptionPlanResponse(BaseModel):
    id: str
    name: str
    code: str
    description: Optional[str] = None
    daily_ai_messages_limit: int
    daily_bill_scans_limit: int
    daily_transactions_limit: int
    max_tokens_per_message: int
    price: float
    currency: str = "INR"
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SubscriptionPlanCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    code: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None
    daily_ai_messages_limit: int = Field(..., ge=0)
    daily_bill_scans_limit: int = Field(..., ge=0)
    daily_transactions_limit: int = Field(..., ge=0)
    max_tokens_per_message: int = Field(default=1500, ge=100)
    price: float = Field(default=0.0, ge=0.0)
    currency: str = "INR"
    is_active: bool = True


class SubscriptionPlanUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = None
    daily_ai_messages_limit: Optional[int] = Field(None, ge=0)
    daily_bill_scans_limit: Optional[int] = Field(None, ge=0)
    daily_transactions_limit: Optional[int] = Field(None, ge=0)
    max_tokens_per_message: Optional[int] = Field(None, ge=100)
    price: Optional[float] = Field(None, ge=0.0)
    currency: Optional[str] = None
    is_active: Optional[bool] = None


class QuotaItem(BaseModel):
    used: int
    limit: int
    remaining: int


class UserUsageSummaryResponse(BaseModel):
    date: str
    plan_code: str
    plan_name: str
    max_tokens_per_message: int
    ai_messages: QuotaItem
    bill_scans: QuotaItem
    transactions: QuotaItem


class PlanUpgradeRequestCreate(BaseModel):
    requested_plan: str = Field(..., description="Plan code ('basic' or 'premium')")
    notes: Optional[str] = Field(None, max_length=500)


class PlanUpgradeRequestResponse(BaseModel):
    id: str
    user_id: str
    user_email: str
    user_name: str
    requested_plan: str
    amount_inr: float
    notes: Optional[str] = None
    status: str
    admin_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminSubscriptionUpdate(BaseModel):
    subscription_plan: str
    subscription_start_date: Optional[datetime] = None
    subscription_end_date: Optional[datetime] = None


class AdminApproveRequest(BaseModel):
    subscription_start_date: Optional[datetime] = None
    subscription_end_date: Optional[datetime] = None
    admin_notes: Optional[str] = None


class AdminRejectRequest(BaseModel):
    admin_notes: Optional[str] = None
