# litigation_deadline_agent/route.py
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from datetime import datetime
from fastapi.responses import FileResponse
from db import get_db, LitigationCase, Deadline, CourtRule
from .schemas import CaseCreate, DeadlineUpdate, CalculateRequest
from .rules_engine import RulesEngine
from .deadline_service import DeadlineService
from .propagation import propagate_deadline_change

router = APIRouter(prefix="/deadlineops", tags=["DeadlineOps"])

# ===================== AUTH (Simple JWT) =====================
@router.post("/login")
async def login(email: str, password: str):
    # Simple demo auth - expand with real hashing later
    if password == "demo123":
        return {
            "access_token": "deadlineops-jwt-token-12345",
            "token_type": "bearer",
            "user": {"email": email, "name": "Attorney User"}
        }
    raise HTTPException(401, "Invalid credentials")

# ===================== UI =====================
@router.get("/ui")
async def serve_ui():
    return FileResponse("static/deadlineops.html")

# ===================== RULES =====================
@router.post("/rules/seed")
async def seed_rules(db: Session = Depends(get_db)):
    RulesEngine.seed_default_rules(db)
    return {"status": "success", "message": "Court rules seeded"}

# ===================== CREATE CASE =====================
@router.post("/cases/create")
async def create_case(case_data: CaseCreate, db: Session = Depends(get_db)):
    case = await DeadlineService.create_case_with_deadlines(db, case_data)
    return {
        "status": "success",
        "case_id": case.id,
        "message": "Case created with deadlines"
    }

# ===================== DEADLINES =====================
@router.get("/deadlines")
async def get_deadlines(case_id: int = None, db: Session = Depends(get_db)):
    if case_id:
        deadlines = db.query(Deadline).filter(Deadline.case_id == case_id).all()
    else:
        deadlines = db.query(Deadline).order_by(Deadline.due_date.asc()).all()
    return deadlines

# @router.put("/deadlines/{deadline_id}")
# async def update_deadline(deadline_id: int, update: DeadlineUpdate, db: Session = Depends(get_db)):
#     """Update deadline + propagate changes"""
#     result = await propagate_deadline_change(db, deadline_id, update.new_due_date)
#     return result

# ===================== UTILS =====================

@router.post("/calculate")
async def calculate_only(
    request: CalculateRequest,
    db: Session = Depends(get_db)
):

    deadlines = RulesEngine.calculate_all_deadlines(
        db=db,
        case_name=request.case_name,
        court=request.court,
        trigger_event=request.trigger_event,
        trigger_date=request.trigger_date
    )

    return {"deadlines": deadlines}

