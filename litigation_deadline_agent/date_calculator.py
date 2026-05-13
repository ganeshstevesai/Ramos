# litigation_deadline_agent/data_calculator.py
from datetime import datetime, timedelta
import holidays

us_holidays = holidays.US()

def is_business_day(date: datetime) -> bool:
    """Check if date is a weekday and not a US holiday"""
    return date.weekday() < 5 and date.date() not in us_holidays

def add_business_days(start_date: datetime, days: int) -> datetime:
    """Add business days, skipping weekends and US holidays"""
    current = start_date
    added = 0
    while added < days:
        current += timedelta(days=1)
        if is_business_day(current):
            added += 1
    return current

def calculate_deadline(trigger_date: datetime, offset_days: int, business_days_only: bool = True) -> datetime:
    """Main function to calculate deadline"""
    if business_days_only:
        return add_business_days(trigger_date, offset_days)
    else:
        return trigger_date + timedelta(days=offset_days)