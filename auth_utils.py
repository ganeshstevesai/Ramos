import random
import hashlib
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from datetime import datetime, timedelta 
from fastapi import  HTTPException, Depends
from db import SessionLocal, Whitelist, OTPVerification
from dotenv import load_dotenv
import os
import msal
import httpx
from typing import Optional
from MVA_Platform.outlook_utils import get_access_token
load_dotenv() 

TENANT_ID = os.getenv("Tenant_ID")
CLIENT_ID = os.getenv("Application_ID")
CLIENT_SECRET = os.getenv("Secret_Value")
USER_EMAIL = os.getenv("MAILBOX_USER")

AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"
SCOPE = ["https://graph.microsoft.com/.default"]

ACCESS_TOKEN = None

def generate_otp():
    return str(random.randint(100000, 999999))

async def send_otp_email(
    to_email: str,
    otp: str
):

    global ACCESS_TOKEN

    if not ACCESS_TOKEN:
        ACCESS_TOKEN = get_access_token()

    url = (
        f"https://graph.microsoft.com/v1.0/"
        f"users/{USER_EMAIL}/sendMail"
    )

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    body = {
        "message": {
            "subject": "Verification Code for Secure Lxintel Access",
            "body": {
                "contentType": "html",
                "content": f"""
                <div style="font-family: Arial;">
                    <h2>Verification Code</h2>
                    <p>Your verification code is:</p>
                    <h1>{otp}</h1>
                    <p>This code expires in 10 minutes.</p>
                </div> 
                """
            },
            "toRecipients": [
                {
                    "emailAddress": {
                        "address": to_email
                    }
                }
            ]
        }
    }

    async with httpx.AsyncClient(
        timeout=30
    ) as client:

        response = await client.post(
            url,
            headers=headers,
            json=body
        )

    # TOKEN EXPIRED
    if response.status_code == 401:

        ACCESS_TOKEN = get_access_token()

        headers["Authorization"] = (
            f"Bearer {ACCESS_TOKEN}"
        )

        async with httpx.AsyncClient(
            timeout=30
        ) as client:

            response = await client.post(
                url,
                headers=headers,
                json=body
            )

    if response.status_code != 202:
        raise Exception(
            f"Graph Email Error: {response.text}"
        )

    return True


async def send_otp(email: str):
    db = SessionLocal()
    try:
        if not await is_authorized(email):
            raise HTTPException(
                status_code=404,
                detail="Email not authorized"
            )
        
        otp = generate_otp()

        await send_otp_email(
            email,
            otp
        )

        # DELETE OLD OTP
        db.query(OTPVerification).filter(
            OTPVerification.email == email.lower()
        ).delete()

        otp_record = OTPVerification(
            email=email.lower(),
            otp=otp,
            expires_at=datetime.utcnow() + timedelta(minutes=10)
        )
        db.add(otp_record)
        db.commit()


        return {
            "message": "OTP sent successfully"
        }

    finally:
        db.close()


async def verify_otp(
    email: str,
    otp: str
):
    db = SessionLocal()
    try:
        otp_record = db.query(
            OTPVerification
        ).filter(
            OTPVerification.email == email.lower()
        ).first()

        if not otp_record:
            raise HTTPException(
                status_code=400,
                detail="OTP not found"
            )

        if otp_record.otp != otp:
            raise HTTPException(
                status_code=400,
                detail="Invalid OTP"
            )

        if datetime.utcnow() > otp_record.expires_at:
            raise HTTPException(
                status_code=400,
                detail="OTP expired"
            )

        db.delete(otp_record)
        db.commit()

        return True

    finally:
        db.close()

async def create_password(
    email: str,
    password: str
):
    db = SessionLocal()
    try:
        user = db.query(Whitelist).filter(
            Whitelist.email == email.lower()
        ).first()

        if not user:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )

        if user.password_hash:
            raise HTTPException(
                status_code=400,
                detail="Password already exists"
            )

        validate_password(password)
        hashed_password = pwd_context.hash(password)
        user.password_hash = hashed_password
        db.commit()

        return {
            "message": "Password created"
        }

    finally:
        db.close()

async def reset_password(
    email: str,
    otp: str,
    new_password: str
):
    db = SessionLocal()
    try:
        otp_record = db.query(
            OTPVerification
        ).filter(
            OTPVerification.email == email.lower()
        ).first()

        if not otp_record:
            raise HTTPException(
                status_code=400,
                detail="OTP not found"
            )

        if otp_record.otp != otp:
            raise HTTPException(
                status_code=400,
                detail="Invalid OTP"
            )

        if datetime.utcnow() > otp_record.expires_at:
            raise HTTPException(
                status_code=400,
                detail="OTP expired"
            )

        user = db.query(Whitelist).filter(Whitelist.email == email.lower()).first()

        if not user:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )
        validate_password(new_password)
        user.password_hash = pwd_context.hash(new_password)
        db.delete(otp_record)
        db.commit()

        return {
            "message": "Password reset successful"
        }

    finally:
        db.close()

async def load_whitelist():
    db = SessionLocal()
    try:
        records = db.query(Whitelist).filter(
            Whitelist.role == "user"
        ).all()

        return [r.email.lower() for r in records]

    finally:
        db.close()

def normalize_email(email: str) -> str:
    return (email or "").strip().lower()

def get_whitelist_user(
    db,
    email: str,
    role: str = "user"
) -> Optional[Whitelist]:
    normalized_email = normalize_email(email)
    if not normalized_email:
        return None

    return db.query(Whitelist).filter(
        Whitelist.email == normalized_email,
        Whitelist.role == role
    ).first()

async def authenticate_authorized_email(
    email: str,
    role: str = "user"
):
    db = SessionLocal()
    try:
        user = get_whitelist_user(db, email, role=role)
        if not user:
            return None

        return {
            "name": user.name,
            "email": user.email,
            "role": user.role
        }
    finally:
        db.close()

def safe_commit(db) -> bool:
    try:
        db.commit()
        return True
    except Exception:
        db.rollback()
        return False

# === Authorization and JWT Auth Functions ===
async def is_authorized(email: str) -> bool:
    return normalize_email(email) in await load_whitelist()

SECRET_KEY = "supersecretkey123"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES"))    
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def get_project_token_secret(project_name: str) -> str:
    return hashlib.sha256(
        f"{SECRET_KEY}:{project_name}".encode("utf-8")
    ).hexdigest()

async def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def create_project_access_token(
    project_name: str,
    data: dict,
    expires_delta: timedelta | None = None
):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({
        "exp": expire,
        "project": project_name
    })
    return jwt.encode(
        to_encode,
        get_project_token_secret(project_name),
        algorithm=ALGORITHM
    )

async def authenticate_user(
    email: str,
    password: str
):

    db = SessionLocal()

    try:

        user = db.query(Whitelist).filter(
            Whitelist.email == email.lower(),
            Whitelist.role == "user"
        ).first()

        if not user:
            return None

        if not user.password_hash:
            raise HTTPException(
                status_code=400,
                detail="Please create password first"
            )

        valid_password = pwd_context.verify(
            password,
            user.password_hash
        )

        if not valid_password:
            return None

        return {
            "email": user.email,
            "role": user.role
        }

    finally:
        db.close()

def validate_password(password: str):

    if len(password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters"
        )
    

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(status_code=401, detail="Unauthorized")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None or not await is_authorized(email):
            raise credentials_exception
        return {"email": email}
    except JWTError:
        raise credentials_exception 

async def validate_project_token(
    token: str,
    project_name: str,
    role: str = "user"
):
    credentials_exception = HTTPException(status_code=401, detail="Unauthorized")

    try:
        payload = jwt.decode(
            token,
            get_project_token_secret(project_name),
            algorithms=[ALGORITHM]
        )
        email = normalize_email(payload.get("sub"))
        token_role = payload.get("role")
        token_project = payload.get("project")

        if not email or token_project != project_name or token_role != role:
            raise credentials_exception

        db = SessionLocal()
        try:
            user = get_whitelist_user(db, email, role=role)
        finally:
            db.close()

        if not user:
            raise credentials_exception

        return {
            "email": user.email,
            "role": user.role
        }
    except JWTError:
        raise credentials_exception
    
# Editor JWT Auth Functions
editor_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/editor/login")
async def get_current_editor(token: str = Depends(editor_oauth2_scheme)):
    try:
        payload = jwt.decode(token, EDITOR_SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("role") != "editor":
            raise HTTPException(status_code=403, detail="Editor only")
        return payload

    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid editor token")

async def authenticate_editor(
    email: str,
    password: str
):
    db = SessionLocal()
    try:
        user = db.query(Whitelist).filter(
            Whitelist.email == email.lower(),
            Whitelist.role == "editor"
        ).first()

        if not user:
            return None

        if not user.password_hash:
            raise HTTPException(
                status_code=400,
                detail="Please create password first"
            )

        valid_password = pwd_context.verify(
            password,
            user.password_hash
        )

        if not valid_password:
            return None

        return {
            "name": user.name,
            "email": user.email,
            "role": "editor"
        }

    finally:
        db.close()

async def is_authorized_editor(email: str) -> bool:
    editor = await authenticate_editor(email)
    return editor is not None

EDITOR_SECRET_KEY = "EDITOR_SECRET_KEY"
ALGORITHM = "HS256"
EDITOR_ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

async def create_editor_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=EDITOR_ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, EDITOR_SECRET_KEY, algorithm=ALGORITHM)

# endpoints for creating lead tokens
async def create_lead_token(lead_id: int, user_email: str):
    payload = {
        "lead_id": lead_id,
        "email": user_email,
        "exp": datetime.utcnow() + timedelta(hours=48)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


async def verify_lead_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except:
        return None
