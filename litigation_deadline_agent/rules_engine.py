# litigation_deadline_agent/rules_engine.py
from sqlalchemy.orm import Session
from datetime import datetime
from .date_calculator import calculate_deadline
from db import CourtRule, Deadline

class RulesEngine:

    @staticmethod
    def seed_default_rules(db: Session):
        """Seed common court rules"""
        default_rules = [
            # Colorado State
            {"court_name": "Colorado State", "trigger_event": "complaint_served", "deadline_type": "Answer Due", "offset_days": 21, "business_days_only": True},
            {"court_name": "Colorado State", "trigger_event": "complaint_served", "deadline_type": "Discovery Cutoff", "offset_days": 180, "business_days_only": False},
            
            # Arizona Federal
            {"court_name": "Arizona Federal", "trigger_event": "motion_filed", "deadline_type": "Response Due", "offset_days": 14, "business_days_only": True},
            
            # California State
            {"court_name": "California State", "trigger_event": "complaint_served", "deadline_type": "Answer Due", "offset_days": 30, "business_days_only": True},
        ]

        for rule in default_rules:
            existing = db.query(CourtRule).filter_by(
                court_name=rule["court_name"],
                trigger_event=rule["trigger_event"],
                deadline_type=rule["deadline_type"]
            ).first()
            
            if not existing:
                new_rule = CourtRule(**rule)
                db.add(new_rule)
        
        db.commit()
        print(" Court rules seeded successfully!")

    @staticmethod
    def get_rules_for_event(db: Session, court: str, trigger_event: str):
        """Fetch rules from database"""
        return db.query(CourtRule).filter(
            CourtRule.court_name.ilike(f"%{court}%"),
            CourtRule.trigger_event.ilike(f"%{trigger_event}%")
        ).all()

    @staticmethod
    def calculate_all_deadlines(db: Session, case_name: str, court: str, trigger_event: str, trigger_date: datetime):
        rules = RulesEngine.get_rules_for_event(db, court, trigger_event)
        deadlines = []

        for rule in rules:
            due_date = calculate_deadline(
                trigger_date, 
                rule.offset_days, 
                rule.business_days_only
            )
            
            deadlines.append({
                "deadline_type": rule.deadline_type,
                "due_date": due_date,
                "description": f"{rule.deadline_type} - {case_name}"
            })
        
        return deadlines