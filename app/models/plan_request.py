from datetime import datetime, timezone
from typing import Optional
from beanie import Document, Indexed, PydanticObjectId
from pydantic import Field


class PlanUpgradeRequest(Document):
    user_id: Indexed(PydanticObjectId)
    user_email: str
    user_name: str
    requested_plan: str  # "basic" | "premium"
    amount_inr: float
    notes: Optional[str] = None
    status: str = "pending"  # "pending" | "approved" | "rejected"
    admin_notes: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    class Settings:
        name = "plan_upgrade_requests"
        use_state_management = True
