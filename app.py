# app.py
from fastapi import FastAPI, HTTPException, Form
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from casevalue.router import router as casevalue_router
from VICP_Attorney_Fees.router import router as VICP_Attorney_Fees
from Settlement_Predictor.router import router as Settlement_Predictor
from Injury_Intelligence.router import router as Injury_Intelligence
# from Demand_optimizer.router import router as Demand_optimizer
# from Demand_qa.router import router as Demand_Quality_Assurance
from Vehicle_loss_Analyzer.router import router as Vehicle_Loss_Analyzer
from Playbook_chatbot.router import router as chatbot_router
# from email2ai.router import router as Email2AI_router
import asyncio
from pathlib import Path
from fastapi.staticfiles import StaticFiles
# from email2ai.router import check_mailbox
from VICP_Prediction.router import router as VICP_Case_Predictor
from FAA_MedCert_Case_Builder.router import router as FAA_MedCert_Case_Builder
from VerdictIQ.router import router as VerdictIQ_router
# from agentic_book_builder.router import router as bookbuilder
from MVA_Platform.router import router as MVA_Lead
from MVA_Platform.outlook_utils import get_latest_leads
from error_tracker import (
    unhandled_exception_handler,
    http_exception_handler,
    validation_exception_handler,
    starlette_exception_handler
)
from admin.router import admin_router
from admin.auth import (
    verify_admin_credentials,
    create_admin_token
)

from litigation_deadline_agent.route import router as deadline_router
app = FastAPI(title="LxIntel") 

# Mount static files for casevalue
CASEVALUE_STATIC = Path(__file__).parent / "casevalue" / "static"
app.mount("/casevalue/static", StaticFiles(directory=str(CASEVALUE_STATIC)), name="casevalue_static")

RAMOS_STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(RAMOS_STATIC)), name="repo_static")

@app.get("/")
async def home():
    return FileResponse("static/index.html")      

@app.get("/adminpanel")
async def admin_panel():
    return FileResponse("static/admin_panel.html")

@app.post("/admin/login")
async def admin_login(
    email: str = Form(...),
    password: str = Form(...)
):
    if not await verify_admin_credentials(email, password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = await create_admin_token()
    return {"access_token": token, "token_type": "bearer"}

@app.get("/editorpanel")
async def admin_panel():
    return FileResponse("static/editors_login.html")

app.include_router(admin_router)
app.include_router(casevalue_router , prefix="/casevalue")
app.include_router(VICP_Attorney_Fees , prefix="/VICP-Attorney-Fees")
app.include_router(VICP_Attorney_Fees , prefix="/VICP_Attorney_Fees")
app.include_router(Settlement_Predictor , prefix="/Settlement_Predictor")
app.include_router(Injury_Intelligence , prefix="/Injury_Intelligence")
# app.include_router(Demand_optimizer , prefix="/Demand_optimizer")
# app.include_router(Demand_Quality_Assurance , prefix="/Demand_Quality_Assurance")
app.include_router(Vehicle_Loss_Analyzer , prefix="/Vehicle_loss_Analyzer")
app.include_router(Vehicle_Loss_Analyzer , prefix="/Vehicle_Loss_Analyzer")
app.include_router(chatbot_router , prefix="/Playbook_chatbot")
app.include_router(chatbot_router , prefix="/Playbook_Chatbot")
# app.include_router(Email2AI_router , prefix="/Email2AI")
app.include_router(VICP_Case_Predictor, prefix="/vicp_prediction")
app.include_router(FAA_MedCert_Case_Builder, prefix="/FAA_MedCert_Case_Builder")
app.include_router(VerdictIQ_router, prefix="/VerdictIQ")
# app.include_router(bookbuilder, prefix="/bookbuilder")
app.include_router(MVA_Lead, prefix="/intakeops")
app.include_router(MVA_Lead, prefix="/MVA_Platform")
app.include_router(deadline_router , prefix="/litigation_deadline_agent")

# error handlers
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(StarletteHTTPException, starlette_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    # allow_origins=[
    #     "https://medicalsummarytool.lxintel.net",
    #     "https://lxintel.net",
    #     "https://www.lxintel.net",
    # ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# @app.on_event("startup")
# async def start_email_listener():
#     print("Starting Email2AI mailbox listener...")
#     asyncio.create_task(check_mailbox())

# @app.on_event("startup")
# async def start_email_worker():
#     print("Starting Outlook mailbox for new leads")
#     asyncio.create_task(get_latest_leads())
