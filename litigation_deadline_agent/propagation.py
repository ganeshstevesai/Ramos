    # litigation_deadline_agent/services/propagation.py
from sqlalchemy.orm import Session
from datetime import datetime
from db import Deadline

async def propagate_deadline_change(db: Session, deadline_id: int, new_due_date: datetime):
    """Recalculate dependent deadlines when a trigger changes"""
    deadline = db.query(Deadline).filter(Deadline.id == deadline_id).first()
    if not deadline:
        raise HTTPException(404, "Deadline not found")

    old_due_date = deadline.due_date
    deadline.due_date = new_due_date
    db.commit()

    # Simple propagation: shift all later deadlines by same delta
    delta = new_due_date - old_due_date

    later_deadlines = db.query(Deadline).filter(
        Deadline.case_id == deadline.case_id,
        Deadline.due_date > old_due_date
    ).all()

    for d in later_deadlines:
        d.due_date = d.due_date + delta

    db.commit()

    return {
        "status": "success",
        "message": f"Deadline updated and {len(later_deadlines)} dependent deadlines recalculated",
        "shifted_days": delta.days
    }   