# db.py 
import hashlib
import uuid
from datetime import datetime
import os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Date, func, UniqueConstraint, Float, ForeignKey, DECIMAL, Boolean, Enum, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship

MYSQL_DATABASE_URL = os.getenv("DATABASE_URL")
#print("DB URL here -----",MYSQL_DATABASE_URL)

# Configure engine based on database type
if MYSQL_DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        MYSQL_DATABASE_URL,
        echo=False
    )
else:
    engine = create_engine(
        MYSQL_DATABASE_URL,
        pool_pre_ping=True,
        connect_args={
            "ssl": {
                "ssl_verify_cert": False
            }
        },
        echo=False
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class PromptLog(Base):
    __tablename__ = "prompt_logs"
    id = Column(Integer, primary_key=True, index=True)
    project_name = Column(String(255), index=True, nullable=False)
    user_email = Column(String(255), index=True, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    prompt_text = Column(Text, nullable=False)
    prompt_type = Column(String(100), index=True)
    model = Column(String(100), nullable=True)           
    input_tokens = Column(Integer, default=0, nullable=False)
    output_tokens = Column(Integer, default=0, nullable=False)
    input_cost_usd = Column(Float, nullable=True)
    output_cost_usd = Column(Float, nullable=True)
    response_feedback = Column(String(20), nullable=True)  # "thumbs_up" or "thumbs_down"

class Template(Base):
    __tablename__ = "templates"
    id = Column(Integer, primary_key=True, index=True)
    project_name = Column(String(255), index=True, nullable=False)
    user_email = Column(String(255), index=True, nullable=False)
    template_name = Column(String(255), index=True, nullable=False)
    description = Column(Text)
    tags = Column(String(255))
    template_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

class ActiveSession(Base):
    __tablename__ = "active_sessions"
    id = Column(Integer, primary_key=True, index=True)
    project_name = Column(String(255), index=True, nullable=False)
    user_email = Column(String(255), index=True, nullable=False)
    last_activity_timestamp = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )
    session_id = Column(String(255), unique=True, nullable=True)
    device_id = Column(String(255))

class ApiErrorLog(Base):
    __tablename__ = "api_error_logs"

    id = Column(Integer, primary_key=True, index=True)

    tool = Column(String(100), index=True, nullable=False)
    api = Column(String(255), index=True, nullable=False)

    error_type = Column(String(150), nullable=False)
    category = Column(String(100), index=True)

    message = Column(Text)
    stack_trace = Column(Text)

    status_code = Column(Integer)

    request_id = Column(String(255), index=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True
    )

class ChatHistoryPlaybook(Base):
    __tablename__ = "chat_history_playbook"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String(255), index=True)
    question = Column(Text)
    answer = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class Email2AI(Base):
    __tablename__ = "email2ai"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    birthdate_code = Column(String(8), nullable=False)
    primary_email = Column(String(255), unique=True, nullable=False)
    secondary_email = Column(String(255), unique=True, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Email2AIRequestLog(Base):
    __tablename__ = "email2ai_requests_log"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("email2ai.id"), nullable=True)
    sender_email = Column(String(255), nullable=False)
    subject = Column(String(500))
    prompt_text = Column(Text, nullable=False)
    attachment_name = Column(String(255))
    attachment_type = Column(String(50))
    attachment_size = Column(Integer) 
    input_tokens = Column(Integer, default=0, nullable=False)
    output_tokens = Column(Integer, default=0, nullable=False)
    input_cost_usd = Column(Float, nullable=True)
    output_cost_usd = Column(Float, nullable=True)    
    response_time = Column(Float)
    status = Column(String(50))  # success / failed / rejected
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user = relationship("Email2AI")

class LedgerRun(Base):
    __tablename__ = "ledger_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(String(64), unique=True, index=True, nullable=False)
    project_name = Column(String(255), index=True)
    user_email = Column(String(255), index=True)
    source_filename = Column(String(255))
    total_rows = Column(Integer)
    generated_rows = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    entries = relationship("LedgerEntry", back_populates="run")

class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(
        String(64),
        ForeignKey("ledger_runs.run_id", ondelete="CASCADE"),
        index=True
    )
    date = Column(Date)
    timekeeper = Column(String(255))
    source_staff_code = Column(String(50), index=True)
    assigned_staff_code = Column(String(50), index=True)
    assigned_role = Column(String(50))  # "paralegal" / "lead_attorney"
    entry_type = Column(String(20), index=True)  # "direct" / "derived"
    sheet_name = Column(String(255), index=True)
    needs_review = Column(Boolean, default=False)
    description = Column(Text)
    hours = Column(Float)
    category = Column(String(100), index=True)
    source = Column(String(50), default="generated")
    status = Column(String(50), default="pending", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True))
    run = relationship("LedgerRun", back_populates="entries")
    audit = relationship("LedgerEntryAudit", back_populates="entry", uselist=False)
    edit_history = relationship("LedgerEditHistory", back_populates="entry", cascade="all, delete-orphan")

class LedgerEntryAudit(Base):
    __tablename__ = "ledger_entry_audit"

    id = Column(Integer, primary_key=True)
    entry_id = Column(
        Integer,
        ForeignKey("ledger_entries.id", ondelete="CASCADE"),
        index=True
    )
    # original input
    original_memo = Column(Text)
    normalized_text = Column(Text)
    # classification results
    primary_category = Column(String(100))
    secondary_category = Column(String(100))
    confidence = Column(Float)
    # clustering info
    cluster_size = Column(Integer)
    cluster_date = Column(Date)
    mixed = Column(Boolean)
    # generated entry
    generated_description = Column(Text)
    generated_hours = Column(Float)
    generated_category = Column(String(100))
    # quality flags
    flag_reason = Column(String(100))
    entry_type = Column(String(20))
    assigned_role = Column(String(50))
    # optional
    entry = relationship("LedgerEntry", back_populates="audit")

class LedgerEditHistory(Base):
    __tablename__ = "ledger_edit_history"

    id = Column(Integer, primary_key=True)
    entry_id = Column(
        Integer,
        ForeignKey("ledger_entries.id", ondelete="CASCADE"),
        index=True
    )
    field_name = Column(String(100))
    old_value = Column(Text)
    new_value = Column(Text)
    edited_by = Column(String(255))
    edited_at = Column(DateTime(timezone=True), server_default=func.now())
    entry = relationship("LedgerEntry", back_populates="edit_history")

class LedgerSummaryRun(Base):
    __tablename__ = "ledger_summary_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(String(64), unique=True, index=True, nullable=False)
    user_email = Column(String(255), index=True, nullable=False)
    petition_filename = Column(String(255))
    exhibits_filename = Column(String(255))
    paralegal_entries_requested = Column(Integer)
    attorney_entries_generated = Column(Integer)
    total_paralegal_hours_requested = Column(Float)
    summary = Column(JSON)  # {total_attorney_hours, total_attorney_fees}
    status = Column(String(50), default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    entries = relationship(
        "LedgerSummaryEntry",
        back_populates="run",
        cascade="all, delete-orphan"
    )


class LedgerSummaryEntry(Base):
    __tablename__ = "ledger_summary_entries"
    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(
        String(64),
        ForeignKey("ledger_summary_runs.run_id", ondelete="CASCADE"),
        index=True
    )
    assigned_role = Column(String(50))  # paralegal / lead_attorney
    task = Column(Text)
    hours = Column(Float)
    category = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    run = relationship("LedgerSummaryRun", back_populates="entries")

class Whitelist(Base):
    __tablename__ = "whitelist"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    email = Column(String(255), index=True, nullable=False)
    password_hash = Column(String(255), nullable=True)

    role = Column(
        Enum("user", "editor", name="whitelist_roles"),
        nullable=False,
        index=True
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("email", "role", name="uq_email_role"),
    )

class OTPVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), nullable=False, index=True)
    otp = Column(String(10), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class IntakeSpecialist(Base):
    __tablename__ = "intake_specialists"

    id = Column(Integer, primary_key=True, index=True)
    practice_area = Column(String(50), index=True, nullable=False)
    position = Column(Integer, nullable=False)  
    email = Column(String(255), nullable=False)

    __table_args__ = (
        UniqueConstraint("practice_area", "position", name="uq_practice_position"),
    )

class MedCertFiles(Base):
    __tablename__ = "medcert_files"

    id = Column(Integer, primary_key=True, index=True)
    zip_filename = Column(String(255))
    session_id = Column(String(36), index=True)
    user_email = Column(String(255), index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class MedCertRuns(Base):
    __tablename__ = "medcert_case_runs"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), index=True)
    user_email = Column(String(255), index=True)

    case_header = Column(JSON)
    addressee_logic = Column(JSON)
    procedural_stage = Column(JSON)
    documents = Column(JSON)
    taxonomy = Column(JSON)
    issue_stack = Column(JSON)
    fact_model = Column(JSON)
    timeline = Column(JSON)
    missing_items = Column(JSON)
    guideline_checklists = Column(JSON)
    draft_outline = Column(JSON)

    created_at = Column(DateTime, server_default=func.now())

class BookProject(Base):
    __tablename__ = "book_projects"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255))
    created_by = Column(String(255), index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    chapter_cards = relationship("ChapterCard", backref="project", cascade="all, delete-orphan")
    # sources = relationship("Source", back_populates="project", cascade="all, delete-orphan")

class BookConcept(Base):
    __tablename__ = "book_concepts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id"), index=True)

    working_title = Column(String(255))
    concept_brief = Column(Text)

    original_thesis = Column(Text) 
    refined_thesis = Column(Text)

    why_now = Column(Text)
    target_reader = Column(Text)
    author_qualification = Column(Text)

    novelty_claim = Column(Text)
    anti_goals = Column(Text)

    status = Column(String(50), default="draft")  # draft / refined / locked

    created_at = Column(DateTime(timezone=True), server_default=func.now())

class NoveltyScan(Base):
    __tablename__ = "novelty_scans"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id"))

    query_context = Column(Text)

    overlapping_titles = Column(JSON)
    adjacent_books = Column(JSON)

    gap_analysis = Column(JSON)
    derivative_risk = Column(Text)
    uniqueness_summary = Column(Text)
    recommendations = Column(JSON)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

class AuthorityMap(Base):
    __tablename__ = "authority_maps"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id"))

    why_author_credible = Column(Text)
    experience_areas = Column(JSON)
    weak_areas = Column(JSON)
    caution_flags = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

class StoryBankItem(Base):
    __tablename__ = "story_bank_items"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id"))

    title = Column(String(255))
    type = Column(String(50))  # story / analogy / case / scene / metaphor

    content = Column(Text)

    linked_chapter_id = Column(String(36), ForeignKey("chapter_cards.id", ondelete="SET NULL"), nullable=True)

    approved = Column(Boolean, default=False)

    tags = Column(JSON)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

class StructureOption(Base):
    __tablename__ = "structure_options"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id"))

    option_name = Column(String(255))
    option_summary = Column(Text)

    chapter_count_estimate = Column(String(255))

    why_this_structure_fits = Column(Text)

    recommended = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ChapterCard(Base):
    __tablename__ = "chapter_cards"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id"))

    title_placeholder = Column(String(255))

    mission = Column(Text)
    main_claim = Column(Text)

    rough_word_target = Column(Integer)

    linked_story_ids = Column(JSON)
    linked_principle_ids = Column(JSON)

    order_index = Column(Integer)

    approved = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    outlines = relationship("OutlineVersion",backref="chapter",cascade="all, delete-orphan",  passive_deletes=True)

class OutlineVersion(Base):
    __tablename__ = "outline_versions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    chapter_id = Column(String(36), ForeignKey("chapter_cards.id", ondelete="CASCADE"))

    version_number = Column(Integer)

    expanded_outline_text = Column(Text)

    approved = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ConceptQA(Base):
    __tablename__ = "concept_qa"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("book_projects.id", ondelete="CASCADE"))

    question = Column(Text)
    answer = Column(Text)
    is_answered = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    answered_at = Column(DateTime, default=datetime.utcnow)

class Draft(Base):
    __tablename__ = "drafts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    outline_id = Column(
        String(36),
        ForeignKey("outline_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )
    chapter_card_id = Column(
        String(36),
        ForeignKey("chapter_cards.id", ondelete="CASCADE"),
        index=True
    )

    version = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    author_seed_snapshot = Column(Text)
    outline_snapshot = Column(Text)   
    principles_snapshot = Column(JSON)

    generation_type = Column(String(20))  # new / regenerate
    ai_density = Column(Float, default=0.0)

    retrieval_context = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    chapter_card = relationship("ChapterCard", backref="drafts")
    outline = relationship("OutlineVersion", backref="drafts")
    provenance_blocks = relationship("ProvenanceBlock", backref="draft", cascade="all, delete-orphan")
    __table_args__ = (
    UniqueConstraint("chapter_card_id", "version", name="uq_chapter_card_draft_version"),
    )

class ProvenanceBlock(Base):
    __tablename__ = "provenance_blocks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    draft_id = Column(String(36), ForeignKey("drafts.id", ondelete="CASCADE"))
    chapter_id = Column(String(36), ForeignKey("chapter_cards.id", ondelete="CASCADE"))

    block_index = Column(Integer, nullable=False)
    text = Column(Text)

    provenance_type = Column(String(50), nullable=False)
    # e.g.
    # author_original
    # author_dictated
    # ai_rewrite_of_author
    # ai_synthesis_from_tier1
    # ai_synthesis_from_tier1_and_tier4
    # ai_summary_of_source
    # ai_external_research_synthesis

    source_chunk_ids = Column(JSON)  # list of chunk IDs used
    source_ids = Column(JSON)        # list of source IDs used
    ai_confidence = Column(Float, default=1.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Principle(Base):
    __tablename__ = "principles"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    project_id = Column(String(36), ForeignKey("book_projects.id"), nullable=True)

    text = Column(Text, nullable=False)
    status = Column(String(20), default="draft")  

    created_by = Column(String(255), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    project = relationship("BookProject", backref="principles")

class LeadIntake(Base):
    __tablename__ = "leads_intake"

    id = Column(Integer, primary_key=True, index=True)

    email_id = Column(Integer, ForeignKey("emails_raw.id", ondelete="CASCADE"))

    # personal info
    first_name = Column(String(255))
    last_name = Column(String(255))
    email = Column(String(255), index=True)
    phone = Column(String(50))

    # accident info
    state_of_incident = Column(String(255))
    case_type = Column(String(255))
    accident_date = Column(String(255))

    fault = Column(String(255))
    injury_severity = Column(Text)
    medical_treatment = Column(String(255))
    insurance = Column(String(255))
    source = Column(String(255))

    case_description = Column(Text)

    # NAFI output (ENUM in MySQL)
    nafi_tool_recommendation = Column(
        Enum("likely_nafi", "not_nafi", "more_info", "rejected")
    )

    nafi_tool_reason = Column(Text)

    # workflow status (ENUM in MySQL)
    status = Column(
        Enum("pending", "proceed", "declined", "need_info", "escalated"),
        index=True
    )
    decline_type = Column(Text, nullable=True)

    reviewer_note = Column(Text)
    reviewed_by = Column(String(255))
    reviewed_at = Column(DateTime)

    # MySQL tinyint(1)
    email_sent = Column(Boolean)

    received_at = Column(DateTime)

    practice_area = Column(String(50))   # MVA, GPI, CONSUMER
    assigned_group = Column(Integer)     # 1 or 2
    assigned_users = Column(JSON)        # list of 3 emails

    lead_accepted = Column(Boolean, default=False)
    lead_accepted_by = Column(String(255), nullable=True)
    lead_accepted_at = Column(DateTime, nullable=True)

    lead_email_sent_at = Column(DateTime, nullable=True)
    lead_accept_time_seconds = Column(Integer, nullable=True)

    # relationship
    email_record = relationship("EmailRaw")

class EmailRaw(Base):
    __tablename__ = "emails_raw"

    id = Column(Integer, primary_key=True, index=True)

    message_id = Column(String(500))
    subject = Column(String(500))
    sender = Column(String(255))

    recipients = Column(JSON)
    received_at = Column(DateTime)
    sent_at = Column(DateTime)

    conversation_id = Column(String(500), unique=True, index=True)

    body_text = Column(Text)
    body_html = Column(Text)

    created_at = Column(DateTime)

class Referral(Base):
    __tablename__ = "referrals"

    id = Column(Integer, primary_key=True, index=True)

    practice_area = Column(String(100), index=True)

    organization_name = Column(String(100), nullable=False)
    contact_name = Column(String(100), nullable=True)

    phone = Column(String(100), nullable=True)
    email = Column(String(100), nullable=True)

    is_active = Column(Boolean, default=True)
    last_updated = Column(DateTime(timezone=True), server_default=func.now())

class LeadReferral(Base):
    __tablename__ = "lead_referrals"

    id = Column(Integer, primary_key=True)

    lead_id = Column(Integer, ForeignKey("leads_intake.id"))
    referral_id = Column(Integer, ForeignKey("referrals.id"))

    selected_by = Column(Text)
    selected_at = Column(DateTime, default=datetime.utcnow)
    referral = relationship("Referral")
    lead = relationship("LeadIntake")
    __table_args__ = (
        UniqueConstraint('lead_id', 'referral_id', name='uq_lead_referral'),
    )

class JuryStudy(Base):
    __tablename__ = "jury_studies"

    id = Column(Integer, primary_key=True, index=True)
    study_id = Column(String(255), unique=True, index=True, nullable=False)
    case_name = Column(String(255))
    venue = Column(String(255))
    case_type = Column(String(255))
    sample_size = Column(Integer)
    created_date = Column(Date)

class Juror(Base):
    __tablename__ = "jurors"

    id = Column(Integer, primary_key=True, index=True)
    study_id = Column(String(255), index=True, nullable=False)
    juror_external_id = Column(String(255), index=True, nullable=False)
    anchor_condition = Column(String(50))
    defendant_negligent = Column(Boolean)
    initial_anchor_value = Column(Float)
    confidence_score = Column(Float)
    decision_time_seconds = Column(Float)
    created_at = Column(Date)

class JurorAward(Base):
    __tablename__ = "juror_awards"

    id = Column(Integer, primary_key=True, index=True)
    juror_id = Column(String(255), index=True, nullable=False)
    final_verdict_value = Column(Float)
    medical_amount = Column(Float)
    pain_suffering_amount = Column(Float)
    lost_wages_amount = Column(Float)
    future_damages_amount = Column(Float)
    punitive_amount = Column(Float)

class JurorDemographics(Base):
    __tablename__ = "juror_demographics"

    id = Column(Integer, primary_key=True, index=True)
    juror_id = Column(String(255), index=True, nullable=False)
    age = Column(Integer)
    gender = Column(String(50))
    education_level = Column(String(100))
    income_range = Column(String(100))
    political_orientation = Column(String(100))
    prior_jury_service = Column(Boolean)
    prior_personal_injury_experience = Column(Boolean)

class JurorFault(Base):
    __tablename__ = "juror_faults"

    id = Column(Integer, primary_key=True, index=True)
    juror_id = Column(String(255), index=True, nullable=False)
    defendant_fault_percent = Column(Float)
    plaintiff_fault_percent = Column(Float)

class JurorText(Base):
    __tablename__ = "juror_texts"

    id = Column(Integer, primary_key=True, index=True)
    juror_id = Column(String(255), index=True, nullable=False)
    verdict_reasoning_text = Column(Text)

class AnchorResult(Base):
    __tablename__ = "anchor_results"

    id = Column(Integer, primary_key=True, index=True)
    study_id = Column(String(255), index=True, nullable=False)
    anchor_label = Column(String(50))
    anchor_amount = Column(Float)
    group_size = Column(Integer)
    win_rate_percent = Column(Float)
    avg_verdict = Column(Float)
    best_case = Column(Float)
    worst_case = Column(Float)
    expected_value = Column(Float)

class FaultDistribution(Base):
    __tablename__ = "fault_distributions"

    id = Column(Integer, primary_key=True, index=True)
    study_id = Column(String(255), index=True, nullable=False)
    mean_defendant_fault = Column(Float)
    median_defendant_fault = Column(Float)
    mean_plaintiff_fault = Column(Float)
    median_plaintiff_fault = Column(Float)

class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id = Column(Integer, primary_key=True, index=True)
    study_id = Column(String(255), index=True, nullable=False)
    source_filename = Column(String(255))
    row_count_received = Column(Integer)
    jurors_inserted = Column(Integer)
    jurors_updated = Column(Integer)
    warnings_count = Column(Integer)
    status = Column(String(50))
    created_at = Column(Date)
# litigation-deadline-agent
# ===================== LITIGATION DEADLINE OPS MODELS =====================

class LitigationCase(Base):
    __tablename__ = "litigation_cases"  

    id = Column(Integer, primary_key=True, index=True)
    case_name = Column(String(255), nullable=False)
    court = Column(String(255), nullable=False)
    attorney_name = Column(String(255))
    trigger_event = Column(String(100), nullable=False) 
    trigger_date = Column(DateTime, nullable=False)
    user_email = Column(String(255), index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    deadlines = relationship("Deadline", back_populates="case", cascade="all, delete-orphan")


class Deadline(Base):
    __tablename__ = "deadlines"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("litigation_cases.id", ondelete="CASCADE"))
    
    deadline_type = Column(String(255), nullable=False)
    due_date = Column(DateTime, nullable=False)
    description = Column(Text)
    google_event_id = Column(String(255), nullable=True)
    reminder_sent = Column(Boolean, default=False)
    is_completed = Column(Boolean, default=False)
    
    case = relationship("LitigationCase", back_populates="deadlines")


class CourtRule(Base):
    __tablename__ = "court_rules"

    id = Column(Integer, primary_key=True, index=True)
    court_name = Column(String(255), nullable=False, index=True)
    trigger_event = Column(String(100), nullable=False, index=True)
    deadline_type = Column(String(255), nullable=False)
    offset_days = Column(Integer, nullable=False)
    business_days_only = Column(Boolean, default=True)
    notes = Column(Text)


# Create tables (already at bottom of your db.py)
Base.metadata.create_all(bind=engine)

async def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def log_prompt_and_update_activity(
    db: Session,
    project_name: str,
    user_email: str,
    prompt_text: str,
    prompt_type: str,
    model: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    input_cost_usd: float | None = None,
    output_cost_usd: float | None = None,
    response_feedback: str | None = None,
    
):
    prompt_log = PromptLog(
        project_name=project_name,
        user_email=user_email,
        prompt_text=prompt_text,
        prompt_type = prompt_type,
        model = model,        
        input_tokens = input_tokens,
        output_tokens = output_tokens,
        input_cost_usd = input_cost_usd,
        output_cost_usd = output_cost_usd,
        response_feedback=response_feedback  
    )
    db.add(prompt_log)
    db.flush() # Get the prompt_log.id before commit

    session = db.query(ActiveSession).filter(
        ActiveSession.project_name == project_name,
        ActiveSession.user_email == user_email
    ).first()

    if session:
        session.last_activity_timestamp = datetime.utcnow()
    else:
        session = ActiveSession(
            project_name=project_name,
            user_email=user_email,
            session_id=str(uuid.uuid4()),
            device_id="unknown"
        )
        db.add(session)

    db.commit()
    db.refresh(prompt_log)
    return prompt_log 


async def log_api_error(
    db: Session,
    *,
    tool: str,
    api: str,
    error_type: str,
    category: str,
    message: str | None = None,
    stack_trace: str | None = None,
    status_code: int | None = None,
    request_id: str | None = None
):
    error = ApiErrorLog(
        tool=tool,
        api=api,
        error_type=error_type,
        category=category,
        message=message,
        stack_trace=stack_trace,
        status_code=status_code,
        request_id=request_id
    )

    db.add(error)
    db.commit()

async def save_chat_history(db, email, question, answer):

    # insert new record
    new_chat = ChatHistoryPlaybook(
        user_email=email,
        question=question,
        answer=answer
    )

    db.add(new_chat)
    db.commit()

    # fetch chats for this user
    chats = (
        db.query(ChatHistoryPlaybook)
        .filter(ChatHistoryPlaybook.user_email == email)
        .order_by(ChatHistoryPlaybook.created_at.desc())
        .all()
    )

    # if more than 3 → delete oldest
    if len(chats) > 3:
        for chat in chats[3:]:
            db.delete(chat)

        db.commit()