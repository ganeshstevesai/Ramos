import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import statistics
from turtle import pd

from fastapi import APIRouter, HTTPException, Request, Depends,UploadFile
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.templating import Jinja2Templates
from jose import jwt, JWTError
from pathlib import Path
from passlib.context import CryptContext
from datetime import date, datetime, timedelta 
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import Any, Dict, List
from db import  Juror, JurorAward, JurorDemographics, JurorFault, JurorText, get_db, JuryStudy, AnchorResult, FaultDistribution, ActiveSession, SessionLocal, Whitelist
import json
import numpy as np
import pandas as pd
from io import BytesIO

PROJECT_NAME = "VerdictIQ"
WHITELIST_PATH = Path("whitelist.txt")

def load_whitelist():
    authorized_emails = []
    if WHITELIST_PATH.exists():
        with open(WHITELIST_PATH) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if ';' in line:
                    parts = line.split(';')
                    if len(parts) >= 2:
                        authorized_emails.append(parts[1].strip().lower())
                elif '@' in line:
                    authorized_emails.append(line.lower())
    return authorized_emails

# === AUthorization and JWT Auth Functions ===

AUTHORIZED_EMAILS = load_whitelist()

def is_authorized(email: str) -> bool:
    normalized_email = email.strip().lower()
    if normalized_email in AUTHORIZED_EMAILS:
        return True

    db = SessionLocal()
    try:
        user = db.query(Whitelist).filter(
            Whitelist.email == normalized_email,
            Whitelist.role == "user"
        ).first()
        return user is not None
    finally:
        db.close()

# JWT auth setup
SECRET_KEY = "supersecretkey123"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 43200    # 30 days
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.now() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def authenticate_user(email: str):
    """
    Authenticate user by email only.
    Password is ignored.
    """
    if not is_authorized(email):
        return False
    return {"email": email}

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(status_code=401, detail="Unauthorized")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None or not is_authorized(email):
            raise credentials_exception
        return {"email": email}
    except JWTError:
        raise credentials_exception


def normalize_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        value = value.strip()

        try:
            return datetime.fromisoformat(value).date()
        except ValueError:
            pass
        formats = [
            "%d/%m/%Y",   # 24/02/2026
            "%d-%m-%Y",   # 24-02-2026
            "%Y/%m/%d",   # 2026/02/24
            "%m/%d/%Y",   # 02/24/2026
        ]

        for fmt in formats:
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue

        raise ValueError(f"Invalid date format: {value}")

    # pandas Timestamp support
    try:
        return value.to_pydatetime().date()
    except Exception:
        raise ValueError(f"Invalid date format: {value}")
    
def create_studies(db: Session, study_data: dict, jurors: list):
    study = JuryStudy(
    study_id=study_data["study_id"],
    case_name=study_data["study_name"],
    venue=f'{study_data["venue_state"]}, {study_data["venue_county"]}',
    case_type=study_data.get("case_type"),
    sample_size=len(jurors),
    created_date=normalize_date(study_data.get("date_conducted"))
)

    db.add(study)
    db.commit()
    db.refresh(study)

    return study

def process_anchor_results(db: Session, study_id: str, jurors: list, faults: list, save_to_db: bool = True):

    anchor_groups = {}

    for j in jurors:
        anchor_raw = j.get("anchor_condition")
        if not anchor_raw:
            continue  # skip bad rows safely

        anchor = anchor_raw.upper()
        anchor_groups.setdefault(anchor, []).append(j)

    fault_dict = {f.get("juror_id"): f for f in faults if f.get("juror_id")}

    validation_log = []

    for anchor_label, group_jurors in anchor_groups.items():

        group_size = len(group_jurors)

        plaintiff_jurors = [
            j for j in group_jurors
            if fault_dict.get(j.get("juror_id"), {}).get("defendant_negligent") is True
        ]

        win_rate_percent = (
            round((len(plaintiff_jurors) / group_size) * 100, 2)
            if group_size > 0 else None
        )

        verdict_values = [
            j.get("final_verdict_value")
            for j in plaintiff_jurors
            if j.get("final_verdict_value") is not None
        ]

        n = len(verdict_values)

        avg_verdict = round(statistics.mean(verdict_values), 2) if n > 0 else None

        if n == 0:
            best_case = None
            worst_case = None
        elif n < 5:
            best_case = max(verdict_values)
            worst_case = min(verdict_values)
        else:
            best_case = round(np.percentile(verdict_values, 75), 2)
            worst_case = round(np.percentile(verdict_values, 25), 2)


        if avg_verdict is not None and win_rate_percent is not None:
            expected_value = round((win_rate_percent / 100) * float(avg_verdict), 2)
        else:
            expected_value = None

        anchor_amount = None
        if group_jurors:
            anchor_amount = group_jurors[0].get("initial_anchor_value")

        if save_to_db:
            db.add(
                AnchorResult(
                    study_id=study_id,
                    anchor_label=anchor_label,
                    anchor_amount=anchor_amount,
                    group_size=group_size,
                    win_rate_percent=win_rate_percent,
                    avg_verdict=avg_verdict,
                    best_case=best_case,
                    worst_case=worst_case,
                    expected_value=expected_value
                )
            )

        validation_log.append({
            "anchor_label": anchor_label,
            "group_size": group_size,
            "negligent_count": len(plaintiff_jurors),
            "verdicts_used_n": n,
            "percentile_method": "min/max" if n < 5 else "p25/p75",
            "excluded_rows": group_size - n
        })

    if save_to_db:
        db.commit()

    return anchor_groups, fault_dict, validation_log

def process_fault_distribution(db: Session, study_id: str, faults: list, save_to_db: bool = True):

    negligent_faults = [
        f for f in faults if f.get("defendant_negligent") is True
    ]

    if not negligent_faults:
        return

    defendant_values = [
        f.get("defendant_fault_percent")
        for f in negligent_faults
        if f.get("defendant_fault_percent") is not None
    ]

    plaintiff_values = [
        f.get("plaintiff_fault_percent")
        for f in negligent_faults
        if f.get("plaintiff_fault_percent") is not None
    ]

    
    mean_def = round(statistics.mean(defendant_values), 2) if defendant_values else None
    median_def = round(statistics.median(defendant_values), 2) if defendant_values else None
    mean_pl = round(statistics.mean(plaintiff_values), 2) if plaintiff_values else None
    median_pl = round(statistics.median(plaintiff_values), 2) if plaintiff_values else None

    if save_to_db:
        db.add(
            FaultDistribution(
                study_id=study_id,
                mean_defendant_fault=mean_def,
                median_defendant_fault=median_def,
                mean_plaintiff_fault=mean_pl,
                median_plaintiff_fault=median_pl
            )
        )

        db.commit()

def build_summary(anchor_groups: dict, fault_dict: dict):

    summary = []

    for anchor_label, group_jurors in anchor_groups.items():

        N_a = len(group_jurors)

        plaintiff_jurors = [
            j for j in group_jurors
            if fault_dict.get(j["juror_id"], {}).get("defendant_negligent") is True
        ]

        verdict_values = [
            j["final_verdict_value"]
            for j in plaintiff_jurors
            if j.get("final_verdict_value") is not None
        ]

        avg_verdict = round(statistics.mean(verdict_values), 2) if verdict_values else None
        win_rate_percent = round((len(plaintiff_jurors) / N_a) * 100, 2) if N_a else None

        summary.append({
            "anchor_label": anchor_label,
            "N_a": N_a,
            "win_rate_percent": win_rate_percent,
            "avg_verdict": avg_verdict
        })

    return summary


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = (
        df.columns
        .str.strip()
        .str.lower()
        .str.replace(" ", "_")
    )
    return df

def to_null(value):
    if pd.isna(value):
        return None

    if isinstance(value, (np.integer,)):
        return int(value)

    if isinstance(value, (np.floating,)):
        return float(value)

    if isinstance(value, (np.bool_,)):
        return bool(value)

    return value

def to_bool(value):
    if pd.isna(value):
        return None

    if isinstance(value, (bool, np.bool_)):
        return bool(value)

    val = str(value).strip().lower()

    if val in ["true", "1", "yes"]:
        return True

    if val in ["false", "0", "no"]:
        return False

    return None


CONFIG_PATH = Path(__file__).parent / "mapping_config.json"

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    config = json.load(f)

COLUMN_MAPPING = config["column_mapping"]
DEMOGRAPHIC_FIELDS = config["demographic_fields"]

def convert_to_canonical(df: pd.DataFrame) -> Dict[str, Any]:

    df = normalize_columns(df)

    df = df.rename(columns={
        col: COLUMN_MAPPING[col]
        for col in df.columns
        if col in COLUMN_MAPPING
    })

    if df.empty:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")


    first_row = df.iloc[0]

    study = {
        "study_id": to_null(first_row.get("study_id")),
        "study_name": to_null(first_row.get("study_name")),
        "venue_state": to_null(first_row.get("venue_state")),
        "venue_county": to_null(first_row.get("venue_county")),
        "case_type": to_null(first_row.get("case_type")),
        "injury_type": to_null(first_row.get("injury_type")),
        "policy_limits": to_null(first_row.get("policy_limits")),
        "date_conducted": to_null(first_row.get("date_conducted")),
    }

    anchor_results: List[Dict[str, Any]] = []
    fault_distribution: List[Dict[str, Any]] = []


    for _, row in df.iterrows():

        # Anchor condition uppercase
        anchor_condition = row.get("anchor_condition")
        anchor_condition = (
            str(anchor_condition).strip().upper()
            if pd.notna(anchor_condition)
            else None
        )


        demographics = {}

        for field in DEMOGRAPHIC_FIELDS:
            if field not in df.columns:
                continue

            value = row.get(field)

            if field in [
                "prior_jury_service",
                "prior_personal_injury_experience"
            ]:
                value = to_bool(value)
            else:
                value = to_null(value)

            demographics[field] = value

        if not demographics or all(v is None for v in demographics.values()):
            demographics = None


        anchor_results.append({
            "study_id": to_null(row.get("study_id")),
            "juror_id": to_null(row.get("juror_id")),
            "anchor_condition": anchor_condition,
            "initial_anchor_value": to_null(row.get("initial_anchor_value")),
            "initial_verdict_value": to_null(row.get("initial_verdict_value")),
            "final_verdict_value": to_null(row.get("final_verdict_value")),
            "medical_amount": to_null(row.get("medical_amount")),
            "pain_suffering_amount": to_null(row.get("pain_suffering_amount")),
            "lost_wages_amount": to_null(row.get("lost_wages_amount")),
            "future_damages_amount": to_null(row.get("future_damages_amount")),
            "punitive_amount": to_null(row.get("punitive_amount")),
            "confidence_score": to_null(row.get("confidence_score")),
            "anchor_influence_score": to_null(row.get("anchor_influence_score")),
            "decision_time_seconds": to_null(row.get("decision_time_seconds")),
            "demographics": demographics,
            "verdict_reasoning_text": to_null(row.get("verdict_reasoning_text")),
        })

        fault_distribution.append({
            "study_id": to_null(row.get("study_id")),
            "juror_id": to_null(row.get("juror_id")),
            "defendant_negligent": to_bool(row.get("defendant_negligent")),
            "plaintiff_fault_percent": to_null(row.get("plaintiff_fault_percent")),
            "defendant_fault_percent": to_null(row.get("defendant_fault_percent")),
        })

    return {
        "study": study,
        "anchor_results": anchor_results,
        "fault_distribution": fault_distribution
    } 

def ingest_juror_rows(db, study_id: str, payload: dict, source_filename: str = None):
    juror_rows = payload.get("jurors", [])
    if not juror_rows:
        raise HTTPException(status_code=400, detail="No juror rows found")

    inserted = 0
    updated = 0
    warnings = 0

    for row in juror_rows:
        ext_id = row.get("juror_id")
        existing = None
        if ext_id:
            existing = db.query(Juror).filter(Juror.study_id == study_id, Juror.juror_external_id == ext_id).first()

        if existing:
            juror = existing
            updated += 1
        else:
            juror = Juror(
                study_id=study_id,
                juror_external_id=ext_id,
                anchor_condition=row.get("anchor_condition"),
                defendant_negligent=row.get("defendant_negligent"),
                initial_anchor_value = row.get("initial_anchor_value"),
                confidence_score=row.get("confidence_score"),
                decision_time_seconds=row.get("decision_time_seconds"),
                created_at=datetime.utcnow().date()
            )
            db.add(juror)
            db.flush()
            inserted += 1

        # Awards
        award = db.query(JurorAward).filter(
        JurorAward.juror_id == juror.juror_external_id
        ).first()

        if not award:
            award = JurorAward(
                juror_id=juror.juror_external_id
            )
            db.add(award)

        award.final_verdict_value = row.get("final_verdict_value")
        award.medical_amount = row.get("medical_amount")
        award.pain_suffering_amount = row.get("pain_suffering_amount")
        award.lost_wages_amount = row.get("lost_wages_amount")
        award.future_damages_amount = row.get("future_damages_amount")
        award.punitive_amount = row.get("punitive_amount")

        # Fault
        def_fault = row.get("defendant_fault_percent")
        pl_fault = row.get("plaintiff_fault_percent")
        if def_fault is not None and pl_fault is not None:
            if abs(float(def_fault) + float(pl_fault) - 100) > 2:
                warnings += 1
        fault = db.query(JurorFault).filter(
            JurorFault.juror_id == juror.juror_external_id
        ).first()
        if not fault:
            fault = JurorFault(
                juror_id=juror.juror_external_id
            )
            db.add(fault)
        fault.defendant_fault_percent = def_fault
        fault.plaintiff_fault_percent = pl_fault

        # Demographics
        demo = db.query(JurorDemographics).filter(
            JurorDemographics.juror_id == juror.juror_external_id
        ).first()
        if not demo:
            demo = JurorDemographics(
                juror_id=juror.juror_external_id
            )
            db.add(demo)

        demo_data = row.get("demographics") or {}

        demo.age = demo_data.get("age")
        demo.gender = demo_data.get("gender")
        demo.education_level = demo_data.get("education_level")
        demo.income_range = demo_data.get("income_range")
        demo.political_orientation = demo_data.get("political_orientation")
        demo.prior_jury_service = demo_data.get("prior_jury_service")
        demo.prior_personal_injury_experience = demo_data.get("prior_personal_injury_experience")

        text = db.query(JurorText).filter(
            JurorText.juror_id == juror.juror_external_id
        ).first()

        if not text:
            text = JurorText(
                juror_id=juror.juror_external_id
            )
            db.add(text)

        text.verdict_reasoning_text = row.get("verdict_reasoning_text")

    run = IngestionRun(
        study_id=study_id,
        source_filename=source_filename,
        row_count_received=len(juror_rows),
        jurors_inserted=inserted,
        jurors_updated=updated,
        warnings_count=warnings,
        status="SUCCESS",
        created_at=datetime.utcnow().date()
    )
    db.add(run)
    db.commit()

    return {"row_count_received": len(juror_rows), 
            "jurors_inserted": inserted, 
            "jurors_updated": updated, 
            "warnings_count": warnings} 

async def convert_upload(file: UploadFile) -> dict:
    filename = file.filename.lower()
    if not filename.endswith((".xlsx", ".csv", ".json")):
        raise HTTPException(status_code=400, detail="Unsupported file type")

    contents = await file.read()
    
    try:
        if filename.endswith(".csv"):
            df = pd.read_csv(BytesIO(contents))

        elif filename.endswith(".xlsx"):
            df = pd.read_excel(BytesIO(contents))

        elif filename.endswith(".json"):
            data = json.loads(contents.decode("utf-8"))
            return data

    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"File parsing error: {str(e)}"
        )

    canonical_json = convert_to_canonical(df)

    return canonical_json


async def load_json_study(
    canonical_json: dict,
    db: Session
):
    try:
        study_data = canonical_json["study"]
        jurors = canonical_json.get("anchor_results", [])
        faults = canonical_json.get("fault_distribution", [])
    except KeyError as e:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required key in JSON: {str(e)}"
        )

    study = create_studies(db, study_data, jurors)

    anchor_groups, fault_dict, validation_log = process_anchor_results(
        db,
        study.study_id,
        jurors,
        faults,
        save_to_db=True
    )

    process_fault_distribution(db, study.study_id, faults, save_to_db=True)

    summary = build_summary(anchor_groups, fault_dict)

    return {
        "study": study,
        "summary": summary,
        "validation_log": validation_log
    }  


def normalize_anchor(anchor):
    return {
        "anchor_label": anchor.anchor_label,
        "group_size": anchor.group_size,
        "win_rate_percent": float(anchor.win_rate_percent)
        if anchor.win_rate_percent is not None else None,
        "avg_verdict": float(anchor.avg_verdict)
        if anchor.avg_verdict is not None else None,
        "expected_value": float(anchor.expected_value)
        if anchor.expected_value is not None else None,
    }

def normalize_fault(fault):
    if not fault:
        return None

    return {
        "mean_defendant_fault": float(fault.mean_defendant_fault)
        if fault.mean_defendant_fault is not None else None,
        "median_defendant_fault": float(fault.median_defendant_fault)
        if fault.median_defendant_fault is not None else None,
        "mean_plaintiff_fault": float(fault.mean_plaintiff_fault)
        if fault.mean_plaintiff_fault is not None else None,
        "median_plaintiff_fault": float(fault.median_plaintiff_fault)
        if fault.median_plaintiff_fault is not None else None,
    }
