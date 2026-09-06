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
    is_active: bool = True


class SubscriptionPlanUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = None
    daily_ai_messages_limit: Optional[int] = Field(None, ge=0)
    daily_bill_scans_limit: Optional[int] = Field(None, ge=0)
    daily_transactions_limit: Optional[int] = Field(None, ge=0)
    max_tokens_per_message: Optional[int] = Field(None, ge=100)
    price: Optional[float] = Field(None, ge=0.0)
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
