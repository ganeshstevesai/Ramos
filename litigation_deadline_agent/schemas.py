# litigation_deadline_agent/schemas.py
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List

class CaseCreate(BaseModel):
    case_name: str
    court: str
    trigger_event: str
    trigger_date: datetime
    attorney_name: Optional[str] = None
    user_email: Optional[str] = None

class CalculateRequest(BaseModel):
    case_name: str
    court: str
    trigger_event: str
    trigger_date: datetime

class DeadlineUpdate(BaseModel):
    new_due_date: Optional[datetime] = None
    description: Optional[str] = None

class DeadlineResponse(BaseModel):
    id: int
    deadline_type: str
    due_date: datetime
    description: Optional[str]