import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import statistics

from fastapi import APIRouter, File, HTTPException, Request, Depends, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.templating import Jinja2Templates
from jose import jwt, JWTError
from pathlib import Path
from passlib.context import CryptContext
from datetime import datetime, timedelta 
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List
from VerdictIQ.utils import  build_summary, convert_to_canonical, ingest_juror_rows, process_anchor_results, process_fault_distribution , create_studies , authenticate_user, create_access_token, is_authorized, get_current_user,ACCESS_TOKEN_EXPIRE_MINUTES, JurorAward, JurorFault, load_json_study, convert_upload, normalize_anchor, normalize_fault 
from db import IngestionRun, Juror, get_db, JuryStudy, AnchorResult, FaultDistribution, ActiveSession
import json
import numpy as np
from io import BytesIO
import pandas as pd
from fastapi import Query
from auth_utils import safe_commit

router = APIRouter()
templates = Jinja2Templates(directory="VerdictIQ/templates")

PROJECT_NAME = "VerdictIQ"
WHITELIST_PATH = Path("whitelist.txt")

@router.post("/login")
async def login(form_data: OAuth2PasswordRequestForm = Depends(),db: Session = Depends(get_db)):
    user = authenticate_user(form_data.username)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    access_token = create_access_token(
        data={"sub": user["email"]},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    active = db.query(ActiveSession).filter(
        ActiveSession.project_name == PROJECT_NAME,
        ActiveSession.user_email == user["email"]
    ).first()

    if active:
        active.last_activity_timestamp = datetime.now()
    else:
        db.add(ActiveSession(
            project_name=PROJECT_NAME,
            user_email=user["email"],
            last_activity_timestamp=datetime.now()
        ))

    safe_commit(db)
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/verify-email")
async def verify_email(email: str):
    return {"valid": is_authorized(email)}


@router.get("/active-today")
async def active_today(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    today = datetime.now().date()
    active = db.query(ActiveSession.user_email, ActiveSession.last_activity_timestamp).filter(
        ActiveSession.project_name == PROJECT_NAME,
        func.date(ActiveSession.last_activity_timestamp) == today
    ).all()
    return [{"email": email, "last_active": ts.isoformat()} for email, ts in active]


@router.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return templates.get_template("index.html").render({
        "request": request
    })

# @router.post("/studies")
# def create_study(data: dict, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
#     study = JuryStudy(
#         study_id=data["study_id"],
#         case_name=data["case_name"],
#         venue=data["venue"],
#         case_type=data.get("case_type"),
#         sample_size=data["sample_size"],
#         created_date=data.get("created_date")
#     )
#     db.add(study)
#     db.commit()
#     db.refresh(study)

#     return {"id": study.id, "message": "Study created"}

# @router.post("/studies/{study_id}`/anchors`")
# def add_anchor(study_id: int, data: dict, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):

#     study = db.query(JuryStudy).filter(JuryStudy.id == study_id).first()
#     if not study:
#         raise HTTPException(status_code=404, detail="Study not found")

#     anchor = AnchorResult(
#         study_id=study_id,
#         anchor_label=data["anchor_label"],
#         anchor_amount=data["anchor_amount"],
#         group_size=data["group_size"],
#         win_rate_percent=data["win_rate_percent"],
#         avg_verdict=data["avg_verdict"],
#         best_case=data.get("best_case"),
#         worst_case=data.get("worst_case"),
#         expected_value=data.get("expected_value")
#     )

#     db.add(anchor)
#     db.commit()

#     return {"message": "Anchor added"}

# @router.post("/studies/{study_id}/fault")
# def add_fault(study_id: int, data: dict, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):

#     study = db.query(JuryStudy).filter(JuryStudy.id == study_id).first()
#     if not study:
#         raise HTTPException(status_code=404, detail="Study not found")

#     fault = FaultDistribution(
#         study_id=study_id,  
#         mean_defendant_fault=data["mean_defendant_fault"],
#         mean_plaintiff_fault=data["mean_plaintiff_fault"],
#         median_defendant_fault=data.get("median_defendant_fault"),
#         median_plaintiff_fault=data.get("median_plaintiff_fault")
#     )

#     db.add(fault)
#     db.commit()

#     return {"message": "Fault distribution added"}

@router.get("/studies")
def get_studies(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    studies = db.query(JuryStudy).all()

    return [
        {
            "id": s.id,
            "study_id": s.study_id,
            "case_name": s.case_name,
            "venue": s.venue,
            "case_type": s.case_type,
            "sample_size": s.sample_size,
            "created_date": s.created_date,
        }
        for s in studies
    ]

@router.get("/studies/{study_id}")
def get_study(study_id: str, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):

    study = db.query(JuryStudy).filter(JuryStudy.study_id == study_id).first()
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    anchors = db.query(AnchorResult).filter(
        AnchorResult.study_id == study.study_id
    ).all()
    
    fault = db.query(FaultDistribution).filter(
        FaultDistribution.study_id == study.study_id
    ).all()

    return {
        "study_id": study.study_id,
        "case_name": study.case_name,
        "venue": study.venue,
        "case_type": study.case_type,
        "sample_size": study.sample_size,
        "created_date": study.created_date,

        "anchors": [
            {
                "anchor_label": a.anchor_label,
                "anchor_amount": float(a.anchor_amount),
                "group_size": a.group_size,
                "win_rate_percent": float(a.win_rate_percent),
                "avg_verdict": (a.avg_verdict),
                "best_case": float(a.best_case) if a.best_case else None,
                "worst_case": float(a.worst_case) if a.worst_case else None,
                "expected_value": float(a.expected_value) if a.expected_value else None,
            }
            for a in anchors
        ],
        "fault_distribution":
        [
            {
            "mean_defendant_fault": float(fault.mean_defendant_fault) if fault else None,
            "mean_plaintiff_fault": float(fault.mean_plaintiff_fault) if fault else None,
            "median_defendant_fault": float(fault.median_defendant_fault) if fault else None,
            "median_plaintiff_fault": float(fault.median_plaintiff_fault) if fault else None,
            }
            for fault in fault
        ],
    } 

@router.post("/studies/jurors:upload")
async def upload_jurors(
    file: UploadFile = File(...),
    regenerate: bool = Query(False, description="Set True to overwrite existing study"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    canonical_json = await convert_upload(file)
    study_data = canonical_json["study"]
    study_id = study_data["study_id"]

    existing_study = db.query(JuryStudy).filter(JuryStudy.study_id == study_id).first()
    
    if existing_study:
        if not regenerate:
            return {
                "message": f"Study with study_id '{study_id}' already exists",
                "study_id": study_id
            }
        # Delete existing data for regeneration
        db.query(Juror).filter(Juror.study_id == study_id).delete()
        db.query(AnchorResult).filter(AnchorResult.study_id == study_id).delete()
        db.query(FaultDistribution).filter(FaultDistribution.study_id == study_id).delete()
        db.query(JuryStudy).filter(JuryStudy.study_id == study_id).delete()
        db.commit()

    # Load JSON into DB
    study_result = await load_json_study(
        canonical_json=canonical_json,
        db=db
    )

    study = study_result["study"]
    summary = study_result["summary"]
    validation_log = study_result["validation_log"]
    
    study_id = study.study_id

    anchor_rows = canonical_json.get("anchor_results", [])
    fault_rows = canonical_json.get("fault_distribution", [])

    fault_lookup = {
        f.get("juror_id"): f
        for f in fault_rows
        if f.get("juror_id")
    }

    ingest_payload = {"jurors": []}
    seen = set()

    for row in anchor_rows:
        juror_id = row.get("juror_id")
        if not juror_id:
            continue
        if juror_id in seen:
            raise HTTPException(
                status_code=400,
                detail=f"Duplicate juror_id found: {juror_id}"
            )
        seen.add(juror_id)
        demo = row.get("demographics") or {}
        row_flat = {**row, **demo}
        merged = {**row_flat, **fault_lookup.get(juror_id, {})}
        ingest_payload["jurors"].append(merged)

    ingestion_result = ingest_juror_rows(
        db=db,
        study_id=study_id,
        payload=ingest_payload,
        source_filename=file.filename
    )

    return {
        "message": "Study uploaded successfully",
        "study_id": study_id,
        "juror_count": len(ingest_payload["jurors"]),
        "anchor_summary": summary,
        "validation_summary": validation_log,
        "ingestion_summary": ingestion_result,
        "regenerated": existing_study is not None and regenerate
    }

@router.post("/studies/{study_id}/aggregates:recompute")
def recompute_study_aggregates(
    study_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    study = db.query(JuryStudy).filter(
        JuryStudy.study_id == study_id
    ).first()

    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    jurors = db.query(Juror).filter(
        Juror.study_id == study_id
    ).all()

    if not jurors:
        raise HTTPException(status_code=400, detail="No jurors found")

    juror_ids = [j.juror_external_id for j in jurors]

    awards = db.query(JurorAward).filter(
        JurorAward.juror_id.in_(juror_ids)
    ).all()

    faults = db.query(JurorFault).filter(
        JurorFault.juror_id.in_(juror_ids)
    ).all()

    award_map = {a.juror_id: a for a in awards}
    fault_map = {f.juror_id: f for f in faults}

    juror_rows = []
    fault_rows = []

    for j in jurors:
        award = award_map.get(j.juror_external_id)
        fault = fault_map.get(j.juror_external_id)

        juror_rows.append({
            "juror_id": j.juror_external_id,
            "anchor_condition": j.anchor_condition,
            "defendant_negligent": j.defendant_negligent,
            "final_verdict_value": award.final_verdict_value if award else None,
            "initial_anchor_value": j.initial_anchor_value,
        })

        if fault:
            fault_rows.append({
                "juror_id": j.juror_external_id,
                "defendant_negligent": j.defendant_negligent,
                "defendant_fault_percent": fault.defendant_fault_percent,
                "plaintiff_fault_percent": fault.plaintiff_fault_percent
            })

    # ---- Calculate NEW values (IN MEMORY) ----
    anchor_groups, fault_dict, validation_log = process_anchor_results(
        db,
        study_id,
        juror_rows,
        fault_rows,
        save_to_db=False
    ) 

    process_fault_distribution(
        db,
        study_id,
        fault_rows,
        save_to_db=False
    )

    summary = build_summary(anchor_groups, fault_dict)

    # Fetch NEW inserted values (temporary)
    new_anchors = db.query(AnchorResult).filter(
        AnchorResult.study_id == study_id
    ).all()
    
    new_fault = db.query(FaultDistribution).filter(
        FaultDistribution.study_id == study_id
    ).first() 

    # Fetch OLD values before deleting
    existing_anchors = db.query(AnchorResult).filter(
        AnchorResult.study_id == study_id
    ).all()

    existing_fault = db.query(FaultDistribution).filter(
        FaultDistribution.study_id == study_id
    ).first() 


    old_anchor_list = sorted(
        [normalize_anchor(a) for a in existing_anchors],
        key=lambda x: x["anchor_label"]
    )
   
    new_anchor_list = sorted(
        [normalize_anchor(a) for a in new_anchors],
        key=lambda x: x["anchor_label"]
    )

    old_fault_dict = None
    if existing_fault:
        old_fault_dict = {
            "mean_defendant_fault": float(existing_fault.mean_defendant_fault),
            "median_defendant_fault": float(existing_fault.median_defendant_fault),
            "mean_plaintiff_fault": float(existing_fault.mean_plaintiff_fault),
            "median_plaintiff_fault": float(existing_fault.median_plaintiff_fault),
        }

    new_fault_dict = None
    if new_fault:
        new_fault_dict = {
            "mean_defendant_fault": float(new_fault.mean_defendant_fault),
            "median_defendant_fault": float(new_fault.median_defendant_fault),
            "mean_plaintiff_fault": float(new_fault.mean_plaintiff_fault),
            "median_plaintiff_fault": float(new_fault.median_plaintiff_fault),
        }

    # ---- Compare ----
    if old_anchor_list == new_anchor_list and old_fault_dict == new_fault_dict:
        return {
            "message": "Aggregates value are same from previous computation. No update needed.",
            "study_id": study_id
        }

    return {
        "message": "Aggregates updated successfully",
        "study_id": study_id,
        "anchors": new_anchor_list,
        "fault_distribution": new_fault_dict,
        "validation_log": validation_log,
        "summary": summary
    }

@router.get("/studies/{study_id}/jurors")
def get_jurors(
    study_id: str,
    anchor: str | None = Query(None, description="Filter by anchor condition"),
    limit: int | None = Query(None, description="Limit number of results"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    study = db.query(JuryStudy).filter(JuryStudy.study_id == study_id).first()
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    query = db.query(Juror).filter(Juror.study_id == study_id)
    if anchor:
        query = query.filter(Juror.anchor_condition == anchor)

    if limit:
        query = query.limit(limit)

    jurors = query.all()
    if not jurors:
        return {"message": "No jurors found", "jurors": []}

    result = [
        {
            "juror_id": j.juror_external_id,
            "anchor_condition": j.anchor_condition,
            "defendant_negligent": j.defendant_negligent,
            "initial_anchor_value": float(j.initial_anchor_value) if j.initial_anchor_value else None
        }
        for j in jurors
    ]

    return {"study_id": study_id, "jurors": result, "count": len(result)} 

@router.get("/studies/{study_id}/ingestion-runs")
def get_ingestion_runs(
    study_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    study = db.query(JuryStudy).filter(JuryStudy.study_id == study_id).first()
    if not study:
        raise HTTPException(status_code=404, detail="Study not found")

    runs = db.query(IngestionRun).filter(
        IngestionRun.study_id == study_id
    ).order_by(IngestionRun.created_at.desc()).all()

    result = [
        {
            "run_id": r.id,
            "source_filename": r.source_filename,
            "row_count_received": r.row_count_received,
            "jurors_inserted": r.jurors_inserted,
            "jurors_updated": r.jurors_updated,
            "warnings_count": r.warnings_count,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None
        }
        for r in runs
    ]

    return {
        "study_id": study_id,
        "ingestion_runs": result
    }
