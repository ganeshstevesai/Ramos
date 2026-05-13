import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import APIRouter, Depends, HTTPException, Request, Query, Body, UploadFile, File
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql import exists
from db import Whitelist, get_db, LeadIntake, ActiveSession, ApiErrorLog, IntakeSpecialist, Session, Referral, LeadReferral
from auth_utils import authenticate_authorized_email, create_project_access_token, ACCESS_TOKEN_EXPIRE_MINUTES, create_password, is_authorized, reset_password, send_otp, verify_lead_token, create_lead_token, verify_otp, SessionLocal, get_whitelist_user, safe_commit, validate_project_token
from sqlalchemy import func, extract, and_, or_, not_
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from datetime import datetime
from fastapi.templating import Jinja2Templates
from datetime import timedelta
from MVA_Platform.outlook_utils import send_email, get_assigned_users
from MVA_Platform.email_templates import build_approved_email, build_declined_email, build_escalated_email, build_more_info_email, build_declined_with_referrals_email
from admin.router import admin_router
from pydantic import EmailStr, ValidationError, TypeAdapter
from typing import Optional
import pandas as pd
from collections import defaultdict

router = APIRouter()

PROJECT_NAME = "IntakeOps"
# BASE_ACCEPT_URL = "https://lxintel.net/intakeops/accept/lead"
BASE_ACCEPT_URL = "https://laurene-clearheaded-nonaromatically.ngrok-free.dev/intakeops/accept/lead"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

async def get_current_user(token: str = Depends(oauth2_scheme)):
    return await validate_project_token(token, PROJECT_NAME)


jinja_templates = Jinja2Templates(directory="MVA_Platform/templates")

@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return jinja_templates.get_template("index.html").render({"request": request})


@router.post("/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    user = await authenticate_authorized_email(
        form_data.username
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Email not authorized"
        )

    access_token = await create_project_access_token(
        PROJECT_NAME,
        data={
            "sub": user["email"],
            "role": user["role"]
        },
        expires_delta=timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        )
    )

    active = db.query(ActiveSession).filter(
        ActiveSession.project_name == PROJECT_NAME,
        ActiveSession.user_email == user["email"]
    ).first()

    if active:

        active.last_activity_timestamp = datetime.utcnow()

    else:

        db.add(
            ActiveSession(
                project_name=PROJECT_NAME,
                user_email=user["email"],
                last_activity_timestamp=datetime.utcnow()
            )
        )

    safe_commit(db)

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }

@router.get("/verify-email")
async def verify_email(email: str):

    db = SessionLocal()

    try:

        user = get_whitelist_user(db, email)

        if not user:
            raise HTTPException(
                status_code=404,
                detail="Email not authorized"
            )

        return {
            "valid": True,
            "password_created": bool(user.password_hash),
            "role": user.role
        }

    finally:
        db.close()

@router.post("/send/otp")
async def send_otp_api(email: str):

    return await send_otp(email)

@router.post("/verify/otp")
async def verify_otp_api(
    email: str,
    otp: str
):

    await verify_otp(email, otp)

    return {
        "message": "OTP verified successfully"
    }

@router.post("/create/password")
async def create_password_api(
    email: str,
    password: str
):

    return await create_password(
        email,
        password
    )

@router.post("/forgot/password")
async def forgot_password(email: str):

    return await send_otp(email)

@router.post("/reset/password")
async def reset_password_api(
    email: str,
    otp: str,
    new_password: str
):

    return await reset_password(
        email,
        otp,
        new_password
    )

@router.get("/active-today")
async def active_today(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    today = datetime.now().date()
    active = db.query(ActiveSession.user_email, ActiveSession.last_activity_timestamp).filter(
        ActiveSession.project_name == PROJECT_NAME,
        func.date(ActiveSession.last_activity_timestamp) == today
    ).all()
    return [{"email": email, "last_active": ts.isoformat()} for email, ts in active]

@router.get("/leads")
async def get_leads(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    # leads = db.query(LeadIntake).all()

    query = db.query(LeadIntake, exists().where(LeadReferral.lead_id == LeadIntake.id).label("is_referred"))

    # exclude conditions
    query = query.filter(
        not_(
            or_(
                # declined + email_sent = True
                and_(
                    LeadIntake.status == "declined",
                    LeadIntake.email_sent.is_(True)
                ),
                # escalated + email_sent = True
                and_(
                    LeadIntake.status == "escalated",
                    LeadIntake.email_sent.is_(True)
                ),
                # proceed/need_info + email_sent = True + accepted = True
                and_(
                    LeadIntake.status.in_(["proceed", "need_info"]),
                    LeadIntake.email_sent.is_(True),
                    LeadIntake.lead_accepted == True
                )
            )
        )
    )

    # order latest to oldest
    leads = query.order_by(LeadIntake.received_at.desc()).all()

    result = []
    for lead, is_referred in leads:
        result.append({
            "id": lead.id,
            "email_id": lead.email_id,
            "first_name": lead.first_name,
            "last_name": lead.last_name,
            "email": lead.email,
            "phone": lead.phone,
            "state_of_incident": lead.state_of_incident,
            "case_type": lead.case_type,
            "accident_date": lead.accident_date,
            "fault": lead.fault,
            "injury_severity": lead.injury_severity,
            "medical_treatment": lead.medical_treatment,
            "insurance": lead.insurance,
            "source": lead.source,
            "case_description": lead.case_description,
            "nafi_tool_recommendation": lead.nafi_tool_recommendation,
            "nafi_tool_reason": lead.nafi_tool_reason,
            "status": lead.status,
            "decline_type": lead.decline_type,
            "reviewer_note": lead.reviewer_note,
            "reviewed_by": lead.reviewed_by,
            "reviewed_at": lead.reviewed_at,
            "email_sent": lead.email_sent,
            "received_at": lead.received_at,
            "practice_area": lead.practice_area,
            "assigned_group": lead.assigned_group,
            "assigned_users": lead.assigned_users,
            "lead_accepted":  lead.lead_accepted,
            "lead_accepted_by": lead.lead_accepted_by,
            "is_referral_linked": is_referred
        })
    return result

@router.patch("/{lead_id}/status")
async def update_status(
    lead_id: int,
    status: str,
    reviewer_note: str = None,
    escalator_email: str = None,
    decline_type: str = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    lead = db.query(LeadIntake).filter(LeadIntake.id == lead_id).first()

    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    valid_status = ["pending", "need_info", "proceed", "declined", "escalated"]
    VALID_DECLINE_TYPES = ["declined_refer_out", "declined_no_referral"]
    if status not in valid_status:
        raise HTTPException(status_code=400, detail="Invalid status")

    if status == "escalated" and not escalator_email and not reviewer_note:
        raise HTTPException(
            status_code=400,
            detail="Escalated leads require escalator email and reviewer note in query parameter"
        )
    
    if status == "declined":
        if not decline_type:
            raise HTTPException(
                status_code=400,
                detail="decline_type is required when status is declined"
            )

        if decline_type not in VALID_DECLINE_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid decline_type. Must be one of {VALID_DECLINE_TYPES}"
            )

    lead.status = status
    lead.decline_type = decline_type if status == "declined" else None
    lead.reviewed_by = current_user["email"]
    lead.reviewed_at = datetime.now()
    lead.reviewer_note  = reviewer_note 

    if status == "escalated":
        subject = f"Lead Escalation - {lead.first_name} {lead.last_name}"
        body = build_escalated_email({
            "first_name": lead.first_name,
            "last_name": lead.last_name,
            "email": lead.email,
            "phone": lead.phone,
            "case_type": lead.case_type,
            "state_of_incident": lead.state_of_incident,
            "accident_date": lead.accident_date,
            "case_description": lead.case_description
        }, reviewer_note, current_user["email"])

        send_email(escalator_email, subject, body)

        lead.email_sent = True

    db.commit()

    return {
        "message": "Status updated",
        "lead_id": lead_id,
        "new_status": status,
        "reason": reviewer_note
    }

# @router.post("/leads/{lead_id}/edit-email")
# async def edit_email_and_send(
#     lead_id: int,
#     subject: str = Body(None, embed=True),
#     body: str = Body(None, embed=True),
#     practice_area: str = None,
#     assigned_group: int = None,
#     db: Session = Depends(get_db),
#     current_user: dict = Depends(get_current_user)
# ):
#     lead = db.query(LeadIntake).filter(
#         LeadIntake.id == lead_id
#     ).first()

#     if not lead:
#         raise HTTPException(404, "Lead not found")

#     if lead.status not in ["proceed", "declined", "need_info"]:
#         raise HTTPException(400, "Invalid status")

#     if lead.email_sent:
#         raise HTTPException(400, "Email already sent")

#     if not lead.reviewed_by:
#         raise HTTPException(400, "Lead must be reviewed first")

#     try:

#         if lead.status in ["proceed", "need_info"]:

#             if not practice_area:
#                 raise HTTPException(400, "Practice area required")

#             if assigned_group not in [1, 2]:
#                 raise HTTPException(400, "Group must be 1 or 2")

#             assigned_users = await get_assigned_users(practice_area, assigned_group, db)

#             lead.practice_area = practice_area
#             lead.assigned_group = assigned_group
#             lead.assigned_users = assigned_users

            # for user_email in assigned_users:
            #     token = await create_lead_token(lead.id, user_email)
            #     accept_url = f"{BASE_ACCEPT_URL}?token={token}"
            #     final_body = body 

            #     if accept_url not in final_body:
            #         final_body = final_body.replace(
            #             "</body>",
            #             f"""
            #             <br><br>
            #             <a href="{accept_url}"
            #             style="background:#28a745;color:white;padding:14px 22px;text-decoration:none;border-radius:6px;font-size:16px;">
            #             Accept This Intake
            #             </a>
            #             </body>
            #             """
            #         )

#                 send_email("nikhil.stevesai@gmail.com", subject, final_body)
#                 print("Body", body)

#         elif lead.status == "declined":

#             final_body = body 
#             print("Final email body:", final_body)

#             send_email("nikhil.stevesai@gmail.com", subject, final_body)

#         lead.email_sent = True
#         lead.lead_email_sent_at = datetime.now()
#         db.commit()

#     except Exception as e:
#         db.rollback()
#         raise HTTPException(500, f"Failed to send email: {str(e)}")

#     return {
#         "message": "Email sent successfully",
#         "lead_id": lead.id,
#         "edited_used": bool(body)
#     }

@router.post("/{lead_id}/send-email")
async def send_lead_email(
    lead_id: int,
    practice_area: str = None,
    assigned_group: int = None,
    custom_email_body: Optional[str] = Body(None, embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    lead = db.query(LeadIntake).filter(LeadIntake.id == lead_id).first()

    if not lead:
        raise HTTPException(404, "Lead not found")

    if lead.status not in ["proceed", "declined", "need_info"]:
        raise HTTPException(400, "Invalid status")

    if lead.email_sent:
        raise HTTPException(400, "Email already sent")

    if not lead.reviewed_by:
        raise HTTPException(400, "Lead must be reviewed first")

    lead_data = {
        "first_name": lead.first_name,
        "last_name": lead.last_name,
        "email": lead.email,
        "phone": lead.phone,
        "case_type": lead.case_type,
        "state_of_incident": lead.state_of_incident,
        "accident_date": lead.accident_date,
        "case_description": lead.case_description
    }

    reason = lead.reviewer_note
    reviewer_email = lead.reviewed_by

    try:
        if lead.status in ["proceed", "need_info"]:

            if not practice_area:
                raise HTTPException(400, "Practice area required")

            if assigned_group not in [1, 2]:
                raise HTTPException(400, "Group must be 1 or 2")

            assigned_users = await get_assigned_users(practice_area, assigned_group, db)

            lead.practice_area = practice_area
            lead.assigned_group = assigned_group
            lead.assigned_users = assigned_users

            for user_email in assigned_users:

                # create unique token PER USER
                token = await create_lead_token(lead.id, user_email)
                accept_url = f"{BASE_ACCEPT_URL}?token={token}"

                # build body INSIDE loop
                if lead.status == "proceed":
                    subject = f"Approved Lead - {lead.first_name}"
                    default_body = build_approved_email(lead_data,reason,reviewer_email,accept_url)

                else:
                    subject = f"More Info Needed - {lead.first_name}"
                    default_body = build_more_info_email(lead_data,reason,reviewer_email,accept_url)

                body = custom_email_body if custom_email_body else default_body


                if custom_email_body:
                    if accept_url not in body:

                        button_html = f"""
                        <br><br>
                        <a href="{accept_url}"style="background:#28a745; color:white; padding:14px 22px;
                            text-decoration:none;
                            border-radius:6px;
                            font-size:16px;
                            display:inline-block;
                        ">
                            Accept This Intake
                        </a>

                        """
                        # inject before </body>
                        if "</body>" in body:
                            body = body.replace(
                                "</body>",
                                f"{button_html}</body>"
                            )
                        else:
                            body += button_html

                    print("custom body",custom_email_body)

                send_email(
                    user_email,
                    subject,
                    body
                )

        elif lead.status == "declined":
            subject = "Regarding Your Case Evaluation Request"
            if lead.decline_type == "declined_refer_out":
                referrals = db.query(LeadReferral).options(
                    joinedload(LeadReferral.referral)
                ).filter(
                    LeadReferral.lead_id == lead.id
                ).all()

                if not referrals:
                    raise HTTPException(400, "No referrals attached for this lead")

                body = (
                    custom_email_body
                    if custom_email_body
                    else build_declined_with_referrals_email(
                        lead_data,
                        referrals
                    )
                )

            else:
                body = (
                    custom_email_body
                    if custom_email_body
                    else build_declined_email(lead_data)
                )

            send_email("nikhil.stevesai@gmail.com",subject,body)

        lead.email_sent = True
        lead.lead_email_sent_at = datetime.now()
        db.commit()

    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"Failed to send email: {str(e)}")

    return {"message": "Email sent successfully"}


@router.get("/accept/lead", response_class=HTMLResponse)
async def accept_lead(token: str, db: Session = Depends(get_db)):
    payload = await verify_lead_token(token)

    if not payload:
        return "<h2>Invalid or expired link</h2>"

    lead_id = payload.get("lead_id")
    user_email = payload.get("email")

    lead = db.query(LeadIntake).filter(LeadIntake.id == lead_id).first()

    if user_email not in (lead.assigned_users or []):
        return "<h2>You are not authorized to accept this lead</h2>"

    if not lead:
        return "<h2>Lead not found</h2>"

    if lead.lead_accepted:
        return f"<h2>Already accepted by {lead.lead_accepted_by}</h2>"

    # SAVE WHO ACCEPTED
    lead.lead_accepted = True
    lead.lead_accepted_by = user_email 
    lead.lead_accepted_at = datetime.now()

    # CALCULATE RESPONSE TIME
    if lead.lead_email_sent_at:
        diff = datetime.now() - lead.lead_email_sent_at
        lead.lead_accept_time_seconds = int(diff.total_seconds())

    db.commit()

    return f"<h2>Lead {lead_id} accepted by {user_email}</h2>"

@router.get("/intake_specialists")
async def get_intake_specialists(
    practice_area: str = Query(..., description="MVA, GPI, CONSUMER"),
    group: int = Query(..., description="1 or 2"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    practice_area = practice_area.upper()
    if group not in [1, 2]:
        raise HTTPException(400, "Group must be 1 or 2")

    start = 1 if group == 1 else 4
    end = 3 if group == 1 else 6

    users = db.query(IntakeSpecialist).filter(
        IntakeSpecialist.practice_area == practice_area,
        IntakeSpecialist.position.between(start, end)
    ).order_by(IntakeSpecialist.position).all()

    return {
        "practice_area": practice_area,
        "group": group,
        "users": [u.email for u in users]
    }

@admin_router.post("/intakeops/intake_specialists")
async def set_intake_specialist(
    practice_area: str = Body(...),
    email: EmailStr = Body(...),
    position: int = Body(..., ge=1, le=6),
    db: Session = Depends(get_db)
):
    practice_area = practice_area.upper()

    existing = db.query(IntakeSpecialist).filter(
        IntakeSpecialist.practice_area == practice_area,
        IntakeSpecialist.position == position
    ).first()

    if existing:
        old_email = existing.email
        existing.email = email
    else:
        old_email = None
        new_entry = IntakeSpecialist(
            practice_area=practice_area,
            position=position,
            email=email
        )
        db.add(new_entry)

    db.commit()

    return {
        "message": "Email set successfully",
        "practice_area": practice_area,
        "position": position,
        "old_email": old_email,
        "new_email": email
    }
    
email_adapter = TypeAdapter(EmailStr)
@admin_router.post("/intakeops/intake_specialists/bulk")
async def bulk_set_intake_specialists(
    items: list = Body(...),
    db: Session = Depends(get_db)
):
    if not isinstance(items, list):
        raise HTTPException(status_code=400, detail="Request body must be a list")

    results = []

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise HTTPException(status_code=400, detail=f"Item at index {idx} must be an object")

        practice_area = item.get("practice_area")
        email = item.get("email")
        position = item.get("position")

        # ---- Basic validation ----
        if not practice_area or not isinstance(practice_area, str):
            raise HTTPException(status_code=400, detail=f"Invalid practice_area at index {idx}")

        if not isinstance(position, int) or not (1 <= position <= 6):
            raise HTTPException(status_code=400, detail=f"Position must be int between 1-6 at index {idx}")

        try:
            email = email_adapter.validate_python(email)
        except (ValidationError, ValueError):
            raise HTTPException(status_code=400, detail=f"Invalid email at index {idx}")

        practice_area = practice_area.upper()

        existing = db.query(IntakeSpecialist).filter(
            IntakeSpecialist.practice_area == practice_area,
            IntakeSpecialist.position == position
        ).first()

        if existing:
            old_email = existing.email
            existing.email = email
            action = "updated"
        else:
            old_email = None
            db.add(IntakeSpecialist(
                practice_area=practice_area,
                position=position,
                email=email
            ))
            action = "created"

        results.append({
            "practice_area": practice_area,
            "position": position,
            "old_email": old_email,
            "new_email": email,
            "action": action
        })

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Bulk operation successful",
        "total_processed": len(items),
        "results": results
    }


@admin_router.get("/intakeops/intake_specialists")
async def get_intake_specialists(
    practice_area: Optional[str] = Query(None),
    group: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(IntakeSpecialist)

    # Optional filter: practice_area
    if practice_area:
        query = query.filter(
            IntakeSpecialist.practice_area == practice_area.upper()
        )

    # Optional filter: group
    if group:
        if group not in [1, 2]:
            raise HTTPException(400, "Group must be 1 or 2")

        start = 1 if group == 1 else 4
        end = 3 if group == 1 else 6

        query = query.filter(
            IntakeSpecialist.position.between(start, end)
        )

    users = query.order_by(
        IntakeSpecialist.practice_area,
        IntakeSpecialist.position
    ).all()

    return {
        "total": len(users),
        "data": [
            {
                "practice_area": u.practice_area,
                "position": u.position,
                "email": u.email
            }
            for u in users
        ]
    }

@admin_router.get("/intakeops/active-today")
async def admin_active_today(db: Session = Depends(get_db)):
    today = datetime.now().date()

    rows = db.query(
        ActiveSession.user_email,
        ActiveSession.last_activity_timestamp
    ).filter(
        ActiveSession.project_name == PROJECT_NAME,
        func.date(ActiveSession.last_activity_timestamp) == today
    ).all()

    return [
        {"email": email, "last_active": ts.isoformat()}
        for email, ts in rows
    ] 

@admin_router.get("/intakeops/error-logs")
async def get_error_logs(
    category: Optional[str] = None,
    status_code: Optional[int] = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    query = db.query(ApiErrorLog).filter(
        ApiErrorLog.tool == PROJECT_NAME
    )

    if category:
        query = query.filter(ApiErrorLog.category == category)

    if status_code:
        query = query.filter(ApiErrorLog.status_code == status_code)

    logs = (
        query
        .order_by(ApiErrorLog.created_at.desc())
        .limit(limit)
        .all()
    )

    if not logs:
        raise HTTPException(status_code=404, detail="No error logs found")

    return [
        {
            "id": log.id,
            "api": log.api,
            "error_type": log.error_type,
            "category": log.category,
            "message": log.message,
            "status_code": log.status_code,
            "request_id": log.request_id,
            "created_at": log.created_at.isoformat()
        }
        for log in logs
    ]


@router.post("/referrals/import")
async def import_referrals(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    def clean_value(value):
        return None if pd.isna(value) else value

    try:
        if file.filename.endswith(".csv"):
            try:
                df = pd.read_csv(file.file, encoding="utf-8")
            except UnicodeDecodeError:
                file.file.seek(0)
                df = pd.read_csv(file.file, encoding="latin-1")
        else:
            df = pd.read_excel(file.file)

        df.columns = [
            col.replace("\xa0", " ").strip().lower()
            for col in df.columns
        ]

        print("Columns in file:", df.columns.tolist())

        created = 0

        for _, row in df.iterrows():
            law_firm = clean_value(row.get("law firm"))

            if not law_firm:
                continue

            referral = Referral(
                practice_area=clean_value(row.get("case type")),
                organization_name=law_firm,
                contact_name=clean_value(row.get("referred to:")),
                phone=(
                    str(row.get("phone number"))
                    if clean_value(row.get("phone number")) is not None
                    else None
                ),
                email=clean_value(row.get("email")),
                is_active=True
            )

            db.add(referral)
            created += 1

        db.commit()

        return {
            "message": "Import successful",
            "records_created": created
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"Import failed: {str(e)}")
    
@router.get("/referrals/search")
async def search_referrals(
    practice_area: str = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = db.query(Referral).filter(Referral.is_active == True)

    if practice_area:
        query = query.filter(
            Referral.practice_area.ilike(f"%{practice_area.strip()}%")
        )

    subquery = (
        db.query(func.min(Referral.id).label("id"))
        .filter(Referral.is_active == True)
    )
    if practice_area:
        subquery = subquery.filter(
            Referral.practice_area.ilike(f"%{practice_area.strip()}%")
        )
    subquery = subquery.group_by(Referral.email).subquery()
    # Join back to get full row
    query = db.query(Referral).join(subquery, Referral.id == subquery.c.id)

    results = query.all()

    return [
        {
            "id": r.id,
            "organization_name": r.organization_name,
            "phone": r.phone,
            "email": r.email,
            "practice_area": r.practice_area,
            "contact_name": r.contact_name
        }
        for r in results
    ]

@router.get("/referrals/practice-areas")
async def get_practice_areas(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = db.query(
        Referral.practice_area
    ).filter(
        Referral.is_active == True,
        Referral.practice_area.isnot(None)
    )

    results = query.distinct().all()

    return [pa for (pa,) in results]

@router.post("/leads/{lead_id}/referrals")
async def attach_referrals(
    lead_id: int,
    referral_ids: list[int] = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    lead = db.query(LeadIntake).filter(LeadIntake.id == lead_id).first()

    if not lead:
        raise HTTPException(404, "Lead not found")

    if lead.status != "declined":
        raise HTTPException(400, "Referrals can only be added to declined leads")
    
    existing = db.query(LeadReferral).filter(
        LeadReferral.lead_id == lead_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Referrals already linked to this lead. Cannot add more."
        )

    try:
        for rid in referral_ids:
            db.add(LeadReferral(
                lead_id=lead_id,
                referral_id=rid,
                selected_by=current_user["email"]
            ))

        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "One or more referrals already attached")

    return {"message": "Referrals attached successfully"}


@router.get("/leads/{lead_id}/referrals")
async def get_lead_referrals(
    lead_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    results = db.query(LeadReferral).options(
        joinedload(LeadReferral.referral)
    ).filter(
        LeadReferral.lead_id == lead_id
    ).order_by(LeadReferral.selected_at.desc()).all()
    
    if not results:
        return {
            "lead_id": lead_id,
            "message": "No referrals linked to this lead",
            "data": []
        }

    return [
        {
            "id": r.referral.id,
            "organization_name": r.referral.organization_name,
            "phone": r.referral.phone,
            "email": r.referral.email,
            "practice_area": r.referral.practice_area,
            "contact_name": r.referral.contact_name
        }
        for r in results if r.referral
    ]

@router.get("/referrals/analysis")
async def referral_analytics(
    month: int = Query(None, ge=1, le=12),
    year: int = Query(None),
    selected_by: str = Query(None, description="Filter by user email who referred"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    query = db.query(LeadReferral).options(
        joinedload(LeadReferral.referral),
        joinedload(LeadReferral.lead)
    )

    # ---- FILTER: selected_by ----
    if selected_by:
        query = query.filter(LeadReferral.selected_by.ilike(f"%{selected_by}%"))

    # ---- FILTER: month/year ----
    if month:
        query = query.filter(
            LeadReferral.lead.has(
                extract('month', LeadIntake.lead_email_sent_at) == month
            )
        )

    if year:
        query = query.filter(
            LeadReferral.lead.has(
                extract('year', LeadIntake.lead_email_sent_at) == year
            )
        )

    results = query.order_by(LeadReferral.selected_at.desc()).all()

    grouped = {}

    for r in results:
        lead = r.lead
        referral = r.referral

        if not lead or not referral:
            continue

        key = f"{lead.id}_{r.selected_by}"

        if key not in grouped:
            grouped[key] = {
                "lead_id": lead.id,
                "lead_name": f"{lead.first_name} {lead.last_name}",
                "lead_email": lead.email,
                "lead_status": lead.status,
                "decline_type": lead.decline_type,

                "referred_by": r.selected_by,
                "referred_at": r.selected_at.isoformat(),

                "email_sent": lead.email_sent,
                "email_sent_at": (
                    lead.lead_email_sent_at.isoformat()
                    if lead.lead_email_sent_at else None
                ),
                "month": (
                    lead.lead_email_sent_at.strftime("%B")
                    if lead.lead_email_sent_at else None
                ),
                "year": (
                    lead.lead_email_sent_at.year
                    if lead.lead_email_sent_at else None
                ),

                "referrals": []
            }

        grouped[key]["referrals"].append({
            "referral_id": referral.id,
            "referred_organization_name": referral.organization_name,
            "referred_contact_name": referral.contact_name,
            "referral_email": referral.email,
            "referral_phone": referral.phone,
            "practice_area": referral.practice_area
        })

    if not grouped:
        return {
            "total_groups": 0,
            "message": "No referral records found for given filters",
            "data": []
        }

    return {
        "total_groups": len(grouped),
        "data": list(grouped.values())
    }

@router.get("/email-templates")
async def get_email_templates(
    lead_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    import MVA_Platform.email_templates as templates_module

    lead = db.query(LeadIntake).filter(LeadIntake.id == lead_id).first()

    if not lead:
        raise HTTPException(404, "Lead not found")

    if lead.status == "pending":
        return {
            "lead_id": lead.id,
            "status": lead.status,
            "message": "Lead is still pending. Please review and update status before previewing email templates.",
            "templates": []
        }

    if not lead.reviewed_by:
        return {
            "lead_id": lead.id,
            "status": lead.status,
            "message": "Lead must be reviewed before previewing templates.",
            "templates": []
        }

    lead_data = {
        "first_name": lead.first_name,
        "last_name": lead.last_name,
        "email": lead.email,
        "phone": lead.phone,
        "case_type": lead.case_type,
        "state_of_incident": lead.state_of_incident,
        "accident_date": lead.accident_date,
        "case_description": lead.case_description
    }

    reason = lead.reviewer_note or ""
    reviewer_email = lead.reviewed_by or ""

    templates = []

    referrals = db.query(LeadReferral).options(
        joinedload(LeadReferral.referral)
    ).filter(LeadReferral.lead_id == lead.id).all()

    function_names = []

    if lead.status == "proceed":
        function_names = ["build_approved_email"]

    elif lead.status == "need_info":
        function_names = ["build_more_info_email"]

    elif lead.status == "escalated":
        function_names = ["build_escalated_email"]

    elif lead.status == "declined":
        if lead.decline_type == "declined_refer_out":
            if not referrals:
                return {
                    "lead_id": lead.id,
                    "status": lead.status,
                    "message": "No referrals available for this lead, Add the referrals first!",
                    "templates": []
                }
            function_names = ["build_declined_with_referrals_email"]
        else:
            function_names = ["build_declined_email"]

    for func_name in function_names:
        func = getattr(templates_module, func_name)

        try:
            if func_name in ["build_approved_email", "build_more_info_email"]:
                body = func(lead_data, reason, reviewer_email, "PREVIEW_LINK")
                subject = f"{'Approved' if func_name=='build_approved_email' else 'More Info Needed'} - {lead.first_name}"

            elif func_name == "build_escalated_email":
                body = func(lead_data, reason, reviewer_email)
                subject = f"Lead Escalation - {lead.first_name} {lead.last_name}"

            elif func_name == "build_declined_with_referrals_email":
                body = func(lead_data, referrals)
                subject = "Regarding Your Case Evaluation Request"

            else:
                body = func(lead_data)
                subject = "Regarding Your Case Evaluation Request"

            templates.append({
                "template_type": func_name.replace("build_", "").replace("_email", ""),
                "subject": subject,
                "body": body
            })

        except Exception:
            continue

    if not templates:
        return {
            "lead_id": lead.id,
            "status": lead.status,
            "message": "No templates available",
            "templates": []
        }

    return {
        "lead_id": lead.id,
        "status": lead.status,
        "decline_type": lead.decline_type,
        "total_templates": len(templates),
        "templates": templates
    }

# util function for weekly or monthly range
def get_date_range(range_type: str):
    now = datetime.now()

    if range_type == "weekly":
        start = now - timedelta(days=7)   # rolling 7 days
    elif range_type == "monthly":
        start = datetime(now.year, now.month, 1)
    else:
        raise HTTPException(400, "range must be 'weekly' or 'monthly'")

    return start, now

@router.get("/dashboard/summary")
async def dashboard_summary(
    range_type: str = Query("monthly", enum=["weekly","monthly"]),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    start_date, now = get_date_range(range_type)
    today_start = datetime(now.year, now.month, now.day)
    yesterday_start = today_start - timedelta(days=1)

    # BASE DATA
    leads = db.query(LeadIntake).filter(
        LeadIntake.received_at >= start_date
    ).all()

    if range_type == "monthly":
        today_leads = [l for l in leads if l.received_at >= today_start]
        yesterday_leads = [
            l for l in leads
            if yesterday_start <= l.received_at < today_start
        ]
    else:
        today_leads = []
        yesterday_leads = []

    leads_today = len(today_leads)
    leads_yesterday = len(yesterday_leads)

    # 2. OPEN QUEUE 
    status_counts = defaultdict(int)
    rows = db.query(
        LeadIntake.status,
        func.count(LeadIntake.id)
    ).filter(
        LeadIntake.received_at >= start_date
    ).group_by(LeadIntake.status).all()

    for status, count in rows:
        status_counts[status] = count

    pending = status_counts["pending"]
    need_info = status_counts["need_info"]
    escalated = status_counts["escalated"]

    open_queue = pending + need_info + escalated

    # 3. AVG TIME TO REVIEW
    review_times = [
        (l.reviewed_at - l.received_at).total_seconds() / 60
        for l in leads
        if l.reviewed_at and l.received_at
    ]
    avg_review = sum(review_times) / len(review_times) if review_times else 0

    SLA_TARGET = 60  # minutes

    # 4. NAFI RATE
    total_count = len(leads)

    nafi_count = db.query(func.count(LeadIntake.id)).filter(
        LeadIntake.received_at >= start_date,
        LeadIntake.nafi_tool_recommendation == "likely_nafi"
    ).scalar()

    # 5. PROCEED RATE
    proceed_count = db.query(func.count(LeadIntake.id)).filter(
        LeadIntake.received_at >= start_date,
        LeadIntake.status == "proceed"
    ).scalar()

    nafi_rate = (nafi_count / total_count * 100) if total_count else 0
    proceed_rate = (proceed_count / total_count * 100) if total_count else 0

    # 6. AI AGREEMENT
    agree_count = 0
    reviewed_count = 0

    for l in leads:
        if not l.reviewed_at:
            continue

        reviewed_count += 1

        if l.nafi_tool_recommendation == "likely_nafi" and l.status == "declined":
            agree_count += 1
        elif l.nafi_tool_recommendation == "not_nafi" and l.status == "proceed":
            agree_count += 1

    ai_agreement = (agree_count / reviewed_count * 100) if reviewed_count else 0

    # 7. LEAD VELOCITY
    hours_passed = max((now - start_date).total_seconds() / 3600, 1)
    lead_velocity = len(leads) / hours_passed

    # 8. LEADERBOARD 
    leaderboard_query = (
        db.query(
            LeadIntake.lead_accepted_by,
            func.count(LeadIntake.id)
        )
        .filter(
            LeadIntake.lead_accepted == True,
            LeadIntake.lead_accepted_by.isnot(None),
            LeadIntake.received_at >= start_date
        )
        .group_by(LeadIntake.lead_accepted_by)
        .order_by(func.count(LeadIntake.id).desc())
        .limit(3)
        .all()
    )

    leaderboard = [
        {
            "rank": i + 1,
            "name": row[0],
            "intakes": row[1]
        }
        for i, row in enumerate(leaderboard_query)
    ]

    while len(leaderboard) < 3:
        leaderboard.append({
            "rank": len(leaderboard) + 1,
            "name": "—",
            "intakes": 0
        })
    # FINAL RESPONSE 
    return {
        "instrument_panel": {
            "new_leads_today": {
                "value": leads_today,
                "vs_yesterday": leads_yesterday,
                "today": leads_today,
            },
            "open_queue": {
                "total": open_queue,
                "breakdown": {
                    "pending": pending,
                    "need_info": need_info,
                    "escalated": escalated
                }
            },
            "avg_time_to_review": {
                "value": round(avg_review, 1),
                "sla_target": SLA_TARGET
            },
            "nafi_rate": {
                "value": round(nafi_rate, 1)
            },
            "proceed_rate": {
                "value": round(proceed_rate, 1)
            },
            "ai_human_agreement": {
                "value": round(ai_agreement, 1)
            },
            "lead_velocity": {
                "value": round(lead_velocity, 2),
                "unit": "per_hour"
            },
            "top_specialists": leaderboard
        }
    }


@router.get("/analytics")
async def analytics(
    range_type: str = Query("monthly", enum=["weekly","monthly"]),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    start_date, now = get_date_range(range_type)

    leads = db.query(LeadIntake).filter(
        LeadIntake.received_at >= start_date
    ).all()

    weekdays = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]

    # INTAKE BY WEEKDAY
    intake = {d:0 for d in weekdays}

    for l in leads:
        if l.received_at:
            wd = l.received_at.strftime("%a")
            intake[wd] += 1

    # SOURCE MIX
    source = {}
    for l in leads:
        key = l.source or "Other"
        source[key] = source.get(key, 0) + 1

    # CASE TYPE
    case_type = {}
    for l in leads:
        key = l.case_type or "Other"
        case_type[key] = case_type.get(key, 0) + 1

    # DISPOSITION
    disposition = {d:{} for d in weekdays}

    for l in leads:
        if not l.received_at:
            continue

        wd = l.received_at.strftime("%a")

        if l.status == "proceed":
            bucket = "Proceed"
        elif l.status == "declined":
            bucket = "Declined"
        elif l.status == "escalated":
            bucket = "Escalated"
        else:
            bucket = "Pending"

        disposition[wd][bucket] = disposition[wd].get(bucket, 0) + 1

    # NAFI RATE BY SOURCE 

    nafi_by_source = {}

    for l in leads:
        src = l.source or "Other"

        if src not in nafi_by_source:
            nafi_by_source[src] = {"total":0, "nafi":0}

        nafi_by_source[src]["total"] += 1

        if l.nafi_tool_recommendation == "likely_nafi":
            nafi_by_source[src]["nafi"] += 1

    nafi_rate_source = {
    k: {
        "total": v["total"],
        "nafi_count": v["nafi"],
        "nafi_rate": round(
            v["nafi"] / v["total"] * 100,
            1
            ) if v["total"] else 0
        }
        for k, v in nafi_by_source.items()
    }


    referral_area_mix = {}
    referrals = db.query(LeadReferral).join(LeadIntake).options(
    joinedload(LeadReferral.referral)
    ).filter(
        LeadIntake.received_at >= start_date
    ).all()

    for r in referrals:
        if not r.referral:
            continue

        area = r.referral.practice_area or "Other"
        referral_area_mix[area] = referral_area_mix.get(area, 0) + 1

    return {
        "intake_by_weekday": intake,
        "sources": source,
        "case_types": case_type,
        "disposition": disposition,
        "nafi_rate_by_source": nafi_rate_source,
        "referral_areas": referral_area_mix
    }
