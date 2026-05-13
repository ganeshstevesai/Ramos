# outlook service
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import requests
import msal
import os
from dotenv import load_dotenv
from bs4 import BeautifulSoup
from db import SessionLocal, EmailRaw, LeadIntake, IntakeSpecialist, Session
import re
import asyncio
import httpx
from datetime import datetime
from Playbook_chatbot.chat_service.nafi_service import generate_nafi_answer
load_dotenv()

TENANT_ID = os.getenv("Tenant_ID")
CLIENT_ID = os.getenv("Application_ID")
CLIENT_SECRET = os.getenv("Secret_Value")
USER_EMAIL = os.getenv("MAILBOX_USER")

AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"
SCOPE = ["https://graph.microsoft.com/.default"]
GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"

# Global token cache
ACCESS_TOKEN = None

subject_keywords = [
    "new lead",
    "free case evaluation",
    "online form submission",
    "new mva22 intake"
]

def get_access_token():
    global ACCESS_TOKEN

    app = msal.ConfidentialClientApplication(
        CLIENT_ID,
        authority=AUTHORITY,
        client_credential=CLIENT_SECRET
    )

    result = app.acquire_token_for_client(scopes=SCOPE)

    if "access_token" not in result:
        raise Exception(f"Token error: {result}")

    ACCESS_TOKEN = result["access_token"]
    return ACCESS_TOKEN

async def graph_request(url, params=None):
    global ACCESS_TOKEN

    if not ACCESS_TOKEN:
        ACCESS_TOKEN = get_access_token()

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}"
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, headers=headers, params=params)

    if response.status_code == 401:
        print("Token expired, regenerating...")
        ACCESS_TOKEN = get_access_token()
        headers["Authorization"] = f"Bearer {ACCESS_TOKEN}"
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, params=params)

    if response.status_code != 200:
        raise Exception(f"Graph API Error: {response.text}")

    return response.json()

async def get_assigned_users(practice_area: str, group: int, db: Session):
    practice_area = practice_area.upper()

    start = 1 if group == 1 else 4
    end = 3 if group == 1 else 6

    users = db.query(IntakeSpecialist).filter(
        IntakeSpecialist.practice_area == practice_area,
        IntakeSpecialist.position.between(start, end)
    ).order_by(IntakeSpecialist.position).all()

    return [u.email for u in users]

async def fetch_emails():
    """Fetch message IDs first"""
    url = f"{GRAPH_BASE_URL}/users/{USER_EMAIL}/messages"

    params = {
        "$orderby": "receivedDateTime DESC", # or DESC = new to old/ ASC = old to new
        "$select": "id,subject,from,toRecipients,receivedDateTime,body,conversationId",
        "$top": 50
    }

    data = await graph_request(url, params)
    return data.get("value", [])

    # code block to fetch all the emails from the inbox
    # all_messages = []
    
    # # Pagination loop to get ALL emails
    # while url:
    #     data = graph_request(url, params)
    #     messages = data.get("value", [])
    #     all_messages.extend(messages)
        
    #     # Check if there are more pages
    #     if "@odata.nextLink" not in data:
    #         break
            
    #     url = data.get("@odata.nextLink")
    #     params = None  # nextLink already contains query params
    
    # print(f"Fetched {len(all_messages)} total emails from mailbox")
    # return all_messages

def parse_unbounce_lead(body_text: str) -> dict:
    """Parse Unbounce email format where fields are on separate lines"""
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    
    data = {}
    i = 0
    
    # Find where "Submitted Form Data" starts
    while i < len(lines):
        if "Submitted Form Data" in lines[i]:
            i += 1
            break
        i += 1
    
    # Parse field-value pairs (field on one line, value on next)
    while i < len(lines):
        if i + 1 >= len(lines):
            break
            
        field = lines[i].strip()
        value = lines[i + 1].strip()
        
        # Stop if we hit footer text
        if "Access your page details" in field or "Access your page details" in value:
            break
            
        # Skip lines that don't look like field names
        if field and not field.startswith("http") and not "@" in field:
            data[field.lower()] = value
        
        i += 2  # Move to next field-value pair
    
    # Map Unbounce fields to your database schema
    return {
        "first_name": data.get("first_name"),
        "last_name": data.get("last_name"),
        "email": data.get("email"),
        "phone": data.get("phone_number") or data.get("phone"),
        "state_of_incident": data.get("state") or data.get("city"),
        "case_type": data.get("main_reason_for_contacting_ramos_law") or data.get("case_type"),
        "accident_date": None,  # Not in Unbounce format
        "fault": None,  # Not in Unbounce format
        "injury_severity": None,  # Not in Unbounce format
        "medical_treatment": None,  # Not in Unbounce format
        "insurance": None,  # Not in Unbounce format
        "source": "Unbounce Landing Page",  # Mark source
        "case_description": data.get("case_information") or data.get("case_description"),
    }


def parse_datetime(dt_str):
    if not dt_str:
        return None
    return datetime.strptime(dt_str, "%Y-%m-%dT%H:%M:%SZ")

def parse_email_to_dict(body_text: str) -> dict:
    data = {}

    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    i = 0

    while i < len(lines):
        line = lines[i]

        if (":" in line or "?" in line) and not line.endswith(":") and not line.endswith("?"):
            # Split on either : or ?
            if "?" in line and (":" not in line or line.index("?") < line.index(":")):
                parts = line.split("?", 1)
            else:
                parts = line.split(":", 1)
            
            key = parts[0].strip().lower()
            value = parts[1].strip()
            data[key] = value

        elif i + 1 < len(lines) and lines[i + 1].startswith(":"):
            key = line.strip().lower().rstrip("?")  # Remove trailing ? from key
            value = lines[i + 1].replace(":", "").strip()
            i += 1  # skip next line

            # Capture multiline values
            j = i + 1
            extra_lines = []

            while j < len(lines):
                next_line = lines[j]

                # Stop if next key detected
                if (
                    next_line.endswith(":") or
                    next_line.endswith("?") or
                    (j + 1 < len(lines) and lines[j + 1].startswith(":"))
                ):
                    break

                # if re.match(r"^[A-Za-z][A-Za-z0-9 /&()\-]{1,100}\s*[:?]\s*", next_line):
                #     break

                extra_lines.append(next_line)
                j += 1

            if extra_lines:
                value += "\n" + "\n".join(extra_lines)
                i = j - 1

            data[key] = value

        elif line.endswith(":"):
            key = line[:-1].strip().lower()
            i += 1

            value_lines = []

            while i < len(lines):
                next_line = lines[i]

                # Stop only if a NEW key starts
                if re.match(r"^[A-Za-z][A-Za-z0-9 /&()\-]{1,100}\s*[:?]\s*", next_line):
                    break

                value_lines.append(next_line)
                i += 1

            data[key] = "\n".join(value_lines).strip()
            continue

        i += 1

    return data

async def parse_lead(body_text):

    if "unbounce" in body_text.lower() or "a new lead has been captured from your unbounce page" in body_text.lower():
        return parse_unbounce_lead(body_text)

    parsed = parse_email_to_dict(body_text)

    def normalize_key(k: str):
        return re.sub(r'[^a-z0-9 ]', '', k.lower()).strip()

    def get(*keys):
        for search_key in keys:
            search_key = normalize_key(search_key)
            for actual_key in parsed:
                if search_key.lower() in normalize_key(actual_key):
                    return parsed[actual_key]
        return None

    def get_number(val):
        if not val:
            return None
        m = re.search(r"\d+", val)
        return int(m.group()) if m else None

    return {
        "first_name": get("first name", "name"),
        "last_name": get("last name"),
        "email": get("email"),
        "phone": get("phone number", "phone"),
        "state_of_incident": get("state", "state of incident", "location", "city", "location/city", "Where did the accident happen", "Case State"),
        "case_type": get("type of accident", "case type", "main reason for contacting ramos law"),
        "accident_date": get("when did the accident happen", "DOL"),
        "fault": get("who was at fault"),
        "injury_severity": get_number(get("how bad were your injuries")),
        "medical_treatment": get("did you get medical treatment"),
        "insurance": get("do you have insurance"),
        "source": get("source", "referred by", "how did you hear about us"),
        "case_description": get("case description & questions", "case description", "message", "case information", "synopsis", "Facts"),
    }

async def html_to_text(html_content):
    soup = BeautifulSoup(html_content, "lxml")

    # Remove scripts/styles
    for tag in soup(["script", "style"]):
        tag.decompose()

    text = soup.get_text(separator="\n")

    # Clean extra whitespace
    lines = [line.strip() for line in text.splitlines()]
    clean_text = "\n".join([line for line in lines if line])

    return clean_text

async def save_email(db, msg, body_text):
    email = EmailRaw(
        message_id=msg.get("id"),
        subject=msg.get("subject"),
        sender=msg.get("from", {}).get("emailAddress", {}).get("address"),
        recipients=[r["emailAddress"]["address"] for r in msg.get("toRecipients", [])],
        received_at=parse_datetime(msg.get("receivedDateTime")),
        sent_at=parse_datetime(msg.get("sentDateTime")),
        conversation_id=msg.get("conversationId"),
        body_text=body_text,
        body_html=msg.get("body", {}).get("content"),
    )

    db.add(email)
    db.flush()
    # db.commit()
    # db.refresh(email)

    return email

async def save_lead(db, email_obj, data, tool_recommendation=None, tool_reason=None, status="pending", decline_type=None, reviewed_by=None,
    reviewer_note=None, reviewed_at=None ):
    lead = LeadIntake(
        email_record=email_obj,   
        first_name=data.get("first_name"),
        last_name=data.get("last_name"),
        email=data.get("email"),  
        phone=data.get("phone"),
        state_of_incident=data.get("state_of_incident"),
        case_type=data.get("case_type"),
        accident_date=data.get("accident_date"),
        fault=data.get("fault"),
        injury_severity=data.get("injury_severity"),
        medical_treatment=data.get("medical_treatment"),
        insurance=data.get("insurance"),
        source=data.get("source"),
        case_description=data.get("case_description"),
        nafi_tool_recommendation=tool_recommendation,
        nafi_tool_reason=tool_reason,
        status=status,
        decline_type=decline_type,
        reviewed_by=reviewed_by,
        reviewer_note=reviewer_note,
        reviewed_at=reviewed_at,
        received_at=email_obj.received_at
    )


    db.add(lead)
    # db.commit()
    return lead

# for debugging - prints email content in console
async def read_email(msg):
    print("\n" + "=" * 80)

    print(f"Subject: {msg.get('subject')}")
    print(f"From: {msg.get('from', {}).get('emailAddress', {}).get('address')}")
    
    to_list = [r["emailAddress"]["address"] for r in msg.get("toRecipients", [])]
    print(f"To: {to_list}")

    print(f"Received: {msg.get('receivedDateTime')}")
    print(f"Sent: {msg.get('sentDateTime')}")
    print(f"Conversation ID: {msg.get('conversationId')}")

    body = msg.get("body", {}).get("content")
    body_text = await html_to_text(body)
    print("\nBODY:\n")
    print(body_text)

    print("=" * 80)

def is_valid_lead_subject(subject: str) -> bool:
    subject = subject.lower()
    return any(k in subject for k in subject_keywords)

def get_readable_error(error_str: str) -> str:
    return "The NAFI Screening tool was unable to process this request because the case details contain sensitive content, including sexual, hateful, violent, or self-harm-related material."

async def process_emails():
    db = SessionLocal()
    try:
        messages = await fetch_emails()
        for email  in messages:
            m_id = email.get("id")

            existing = db.query(EmailRaw).filter(
                (EmailRaw.message_id == m_id) |
                (EmailRaw.conversation_id == email.get("conversationId"))
            ).first()

            if existing:
                continue   

            subject = email.get("subject")
            if not is_valid_lead_subject(subject):
                continue

            body_html = email.get("body", {}).get("content")
            body_text = await html_to_text(body_html)
            print("body text: ", body_text)

            try:
                raw_email = await save_email(db, email, body_text)
                lead_data = await parse_lead(body_text)
                if not any(lead_data.values()):
                    print(f"skipping lead creation for {m_id} (empty lead data)")
                    continue
                print("lead data for debugging: ",lead_data)
                nafi_input = build_nafi_input(lead_data)
                try:
                    nafi_result, _ = await generate_nafi_answer(nafi_input)
                    # Map status
                    NAFI_MAPPING = {
                        "Likely NAFI": "likely_nafi",
                        "Not NAFI": "not_nafi",
                        "More Information Needed": "more_info"
                    }
                    nafi_tool_recommendation = NAFI_MAPPING.get(nafi_result["result"], "more_info")
                    nafi_tool_reason = nafi_result.get("why")

                except Exception as ai_error:
                    error_str = str(ai_error)

                    # Detect Azure content filter
                    if "content_filter" in error_str or "ResponsibleAIPolicyViolation" in error_str:
                        nafi_tool_recommendation = "rejected"
                        nafi_tool_reason = "The NAFI Screening tool was unable to process this request because the case details contain sensitive content, including sexual, hateful, violent, or self-harm-related material."
                        lead_status = "declined"
                        reviewed_by = "nafi screening tool"
                        reviewer_note = nafi_tool_reason
                        reviewed_at = datetime.now()
                        decline_type="declined_no_referral"
                    else:
                        raise ai_error

                await save_lead(db, raw_email, lead_data, nafi_tool_recommendation, nafi_tool_reason, status=lead_status if nafi_tool_recommendation == "rejected" else "pending", decline_type=decline_type if nafi_tool_recommendation == "rejected" else None, reviewed_by=reviewed_by if nafi_tool_recommendation == "rejected" else None, reviewer_note=reviewer_note if nafi_tool_recommendation == "rejected" else None, reviewed_at=reviewed_at if nafi_tool_recommendation == "rejected" else None)
                db.commit()

            except Exception as e:
                print(f"Error saving {m_id}:", e)
                db.rollback()
    finally:
        db.close()

# function for nafi service data parsing
def build_nafi_input(lead_data: dict):
    """Remove PII and create clean intake summary"""

    filtered = {
        "state_of_incident": lead_data.get("state_of_incident"),
        "case_type": lead_data.get("case_type"),
        "accident_date": lead_data.get("accident_date"),
        "fault": lead_data.get("fault"),
        "injury_severity": lead_data.get("injury_severity"),
        "medical_treatment": lead_data.get("medical_treatment"),
        "insurance": lead_data.get("insurance"),
        "case_description": lead_data.get("case_description"),
    }
    
    data = f"""
    User Case Summary:
    - Case Type: {filtered.get("case_type")}
    - Location: {filtered.get("state_of_incident")}
    - Date: {filtered.get("accident_date")}
    - Insurance: {filtered.get("insurance")}
    - Injury Severity: {filtered.get("injury_severity")} (out of 5)
    - Medical Treatment: {filtered.get("medical_treatment")}
    - Fault: {filtered.get("fault")}

    User Case Description:
    {filtered.get("case_description")}

    
    Allowed Case type categories for system info:
    Personal Injury- GPI (General Personal Injury)
    Auto Accident- MVA (Motor Vehicle Accident)
    Work Comp- WCC (Workers’ Compensation Case)
    Med Mal- MED (Medical Malpractice)
    Aviation- AVM (Aviation Matter)
    Consumer- CPC (Consumer Protection Case)
    Other- GPI (General Personal Injury)

    Rules for Junk or spam emails:
    Before doing any legal classification, check for the following.

    Conditions:
    - Any slur or derogatory cultural, racial, or religious language
    - Profanity directed at a person, group, law firm, or lawyers
    - Threats toward firm, staff, or lawyers
    - Heavy profanity with aggressive tone
    - Spam, nonsense, or incoherent message
    - Extreme emotional rant with little or no factual content
    - Message longer than 200 words AND rambling, repetitive, or contradictory
    - No clear incident or actionable legal issue

    If ANY condition is met, you MUST return:
    - result: Likely NAFI
    - confidence: High
    - why: short explanation (<= 30 words)
    - next_questions: []

    DO NOT ask questions. DO NOT return More Information Needed
    IMPORTANT:
    - These cases are ALWAYS Likely NAFI
    - Do NOT analyze legal merit if these triggers are present
    """
    return data

def send_email(to_email, subject, body):
    global ACCESS_TOKEN

    if not ACCESS_TOKEN:
        ACCESS_TOKEN = get_access_token()

    url = f"{GRAPH_BASE_URL}/users/{USER_EMAIL}/sendMail"

    payload = {
        "message": {
            "subject": subject,
            "body": {
                "contentType": "HTML",
                "content": body
            },
            "toRecipients": [
                {"emailAddress": {"address": to_email}}
            ],
            # "ccRecipients": [
            #     {"emailAddress": {"address": cc_email}}
            # ]
        }
    }

    print("payload:---------- ", payload)

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    response = requests.post(url, headers=headers, json=payload)

    if response.status_code == 401:
        ACCESS_TOKEN = get_access_token()
        headers["Authorization"] = f"Bearer {ACCESS_TOKEN}"
        response = requests.post(url, headers=headers, json=payload)

    if response.status_code != 202:
        raise Exception(f"Email send failed: {response.text}")

# Background worker to periodically check for new emails every 30 seconds
async def get_latest_leads():
    while True:
        print("Checking for new emails in outlook...")
        try:
            await process_emails()
        except Exception as e:
            print("Worker error:", e)
        await asyncio.sleep(30)