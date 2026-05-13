# litigation_deadline_agent/notifications.py
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from db import Deadline

async def send_reminders(db: Session):
    """Send reminders for upcoming deadlines"""
    today = datetime.utcnow()
    
    # Get deadlines due in next 30 days that haven't sent reminder
    upcoming = db.query(Deadline).filter(
        Deadline.reminder_sent == False,
        Deadline.is_completed == False,
        Deadline.due_date <= today + timedelta(days=30),
        Deadline.due_date >= today
    ).all()

    for deadline in upcoming:
        days_left = (deadline.due_date - today).days
        print(f" Reminder: {deadline.deadline_type} due in {days_left} days!")
        
        # In future: Send actual email here
        deadline.reminder_sent = True
        db.commit()

    return len(upcoming)