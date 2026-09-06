from datetime import datetime, timezone
from beanie import Document, Indexed, PydanticObjectId
from pydantic import Field
import pymongo


class UserDailyUsage(Document):
    user_id: Indexed(PydanticObjectId)
    date: Indexed(str)  # YYYY-MM-DD in UTC
    ai_messages_count: int = 0
    bill_scans_count: int = 0
    transactions_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    class Settings:
        name = "user_daily_usages"
        use_state_management = True
        indexes = [
            pymongo.IndexModel(
                [("user_id", pymongo.ASCENDING), ("date", pymongo.ASCENDING)],
                unique=True,
            )
        ]
