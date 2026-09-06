from datetime import datetime, timezone
from typing import Optional
from beanie import Document, Indexed
from pydantic import Field


class SubscriptionPlan(Document):
    name: str
    code: Indexed(str, unique=True)
    description: Optional[str] = None
    daily_ai_messages_limit: int = 10
    daily_bill_scans_limit: int = 3
    daily_transactions_limit: int = 10
    max_tokens_per_message: int = 1500
    price: float = 0.0
    currency: str = "INR"
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    class Settings:
        name = "subscription_plans"
        use_state_management = True
