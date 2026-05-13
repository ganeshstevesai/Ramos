# litigation_deadline_agent/deadline_service.py
from sqlalchemy.orm import Session
from datetime import datetime
from db import LitigationCase, Deadline
from .rules_engine import RulesEngine

class DeadlineService:

    @staticmethod
    async def create_case_with_deadlines(db: Session, case_data: dict):
        """Create case and generate all related deadlines"""
        
        # Create Case
        case = LitigationCase(
            case_name=case_data.case_name,
            court=case_data.court,
            attorney_name=case_data.attorney_name,
            trigger_event=case_data.trigger_event,
            trigger_date=case_data.trigger_date,
            user_email=case_data.user_email
        )
        db.add(case)
        db.commit()
        db.refresh(case)

        # Calculate and create deadlines
        deadlines_data = RulesEngine.calculate_all_deadlines(
            db=db,
            case_name=case.case_name,
            court=case.court,
            trigger_event=case.trigger_event,
            trigger_date=case.trigger_date
        )

        for d in deadlines_data:
            deadline = Deadline(
                case_id=case.id,
                deadline_type=d["deadline_type"],
                due_date=d["due_date"],
                description=d["description"]
            )
            db.add(deadline)

        db.commit()
        return case