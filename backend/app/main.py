"""CampusPilot API: ingestion, agent state, approvals, and audit history."""
import os
import logging
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Depends, File, Header, HTTPException, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from .schemas import *
from .services.store import store
from .services.extractor import extract_notification
from .services.eligibility import check_eligibility
from .background.scheduler import start_scheduler, stop_scheduler
from .auth import create_access_token, current_user, hash_password, verify_password
from .integrations.google import authorization_url, exchange_code, gmail_connected, create_gmail_draft, IntegrationNotConfigured
from jose import JWTError, jwt

app = FastAPI(title="CampusPilot API", description="Autonomous placement opportunity management agent", version="0.2.0")
logger = logging.getLogger("campuspilot.google")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
async def startup():
    start_scheduler()

@app.on_event("shutdown")
async def shutdown():
    stop_scheduler()

@app.post("/api/auth/register", tags=["auth"])
async def register(payload: RegisterInput):
    email = payload.email.strip().lower()
    if store.find_one("users", {"email": email}):
        raise HTTPException(409, "An account with this email already exists")
    user_id = store.new_id()
    user = {"id": user_id, "email": email, "name": payload.name.strip(), "password_hash": hash_password(payload.password), "created_at": store.now()}
    store.put("users", user_id, user)
    profile = StudentProfile(name=user["name"], email=email).model_dump()
    profile["user_id"] = user_id
    store.put("students", user_id, profile)
    return {"access_token": create_access_token(user_id), "token_type": "bearer", "user": {"id": user_id, "name": user["name"], "email": email}}

@app.post("/api/auth/login", tags=["auth"])
async def login(payload: LoginInput):
    user = store.find_one("users", {"email": payload.email.strip().lower()})
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    return {"access_token": create_access_token(user["id"]), "token_type": "bearer", "user": {"id": user["id"], "name": user["name"], "email": user["email"]}}

@app.get("/api/auth/me", tags=["auth"])
async def me(user: dict = Depends(current_user)):
    return {"id": user["id"], "name": user["name"], "email": user["email"]}

@app.get("/api/integrations/google/start", tags=["integrations"])
async def google_start(user: dict = Depends(current_user)):
    try:
        return {"authorization_url": authorization_url(user["id"]), "redirect_uri": os.getenv("GOOGLE_REDIRECT_URI")}
    except IntegrationNotConfigured as exc:
        raise HTTPException(503, str(exc))

@app.get("/api/integrations/google/callback", include_in_schema=False)
async def google_callback(code: str | None = None, state: str | None = None):
    frontend = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
    if not code or not state:
        return RedirectResponse(f"{frontend}?google=missing-authorization")
    try:
        secret = os.getenv("JWT_SECRET", "change-this-development-secret")
        payload = jwt.decode(state, secret, algorithms=["HS256"])
        subject = payload.get("sub", "")
        if not subject.startswith("google:"):
            raise JWTError("Invalid Google OAuth state")
        exchange_code(code, subject.removeprefix("google:"))
        return RedirectResponse(f"{frontend}?google=connected")
    except Exception as exc:
        logger.exception("Google OAuth callback failed: %s", exc)
        return RedirectResponse(f"{frontend}?google=error")

@app.get("/api/integrations/google/status", tags=["integrations"])
async def google_status(user: dict = Depends(current_user)):
    return {"connected": gmail_connected(user["id"]), "configured": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET") and os.getenv("GOOGLE_REDIRECT_URI"))}

def user_id(user: dict = Depends(current_user)) -> str:
    return user["id"]

def log(uid, task_id, step, tool, summary, result, approval=None, error=None):
    store.append_log({"id": store.new_id(), "user_id": uid, "task_id": task_id, "step": step, "tool": tool, "input_summary": summary[:240], "result": result[:500], "approval_status": approval, "error": error, "timestamp": store.now()})

def as_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

@app.get("/api/health", tags=["system"])
async def health_check():
    return {"status": "ok", "service": "campuspilot-api", "timestamp": store.now().isoformat(), "persistence": "mongodb" if store.mongo is not None else "demo-memory"}

@app.get("/api/config/status", tags=["system"])
async def configuration_status():
    return {"mongodb_configured": store.mongo is not None, "gemini_configured": bool(os.getenv("GEMINI_API_KEY")), "google_integrations_configured": bool(os.getenv("GOOGLE_CLIENT_ID"))}

@app.get("/api/profile", response_model=StudentProfile)
async def get_profile(uid: str = Depends(user_id)):
    profile = store.get("students", uid)
    if not profile:
        profile = StudentProfile().model_dump(); profile["user_id"] = uid; store.put("students", uid, profile)
    return StudentProfile.model_validate(profile)

@app.put("/api/profile", response_model=StudentProfile)
async def update_profile(profile: StudentProfile, uid: str = Depends(user_id)):
    value = profile.model_dump(); value["user_id"] = uid; store.put("students", uid, value); return value

@app.get("/api/opportunities", response_model=list[Opportunity])
async def opportunities(uid: str = Depends(user_id)):
    return sorted(store.values("opportunities", uid), key=lambda x: x.get("deadline") or datetime.max.replace(tzinfo=timezone.utc))

@app.post("/api/notifications/process", response_model=Opportunity)
async def process_notification(payload: NotificationInput, uid: str = Depends(user_id)):
    task_id = store.new_id(); now = store.now()
    extracted = extract_notification(payload.text, payload.source_name)
    duplicate = next((x for x in store.values("opportunities", uid) if x.get("source_hash") == extracted["source_hash"]), None)
    if duplicate:
        enriched = False
        for field in ("company", "role", "deadline", "minimum_cgpa", "eligible_departments", "required_skills"):
            if not duplicate.get(field) and extracted.get(field):
                duplicate[field] = extracted[field]
                enriched = True
        if enriched:
            duplicate["needs_verification"] = [name for name in ("company", "role", "deadline") if not duplicate.get(name)]
            duplicate["extraction_confidence"] = extracted.get("extraction_confidence", duplicate.get("extraction_confidence", 0))
            profile = await get_profile(uid)
            duplicate["eligibility"], duplicate["eligibility_reason"] = check_eligibility(duplicate, profile)
            store.put("opportunities", duplicate["id"], duplicate)
            log(uid, task_id, "DUPLICATE_ENRICHED", "notification_update", payload.source_name, "Existing opportunity details updated")
        log(uid, task_id, "DUPLICATE_SKIPPED", "duplicate_guard", payload.source_name, "Notification already exists")
        raise HTTPException(409, detail={"message": "Duplicate notification", "opportunity_id": duplicate["id"]})
    log(uid, task_id, "RECEIVED", "notification_input", payload.source_name, "Notification accepted")
    log(uid, task_id, "EXTRACTED", "extract_notification", payload.source_name, "Structured fields extracted")
    profile = await get_profile(uid); eligibility, reason = check_eligibility(extracted, profile)
    value = {**extracted, "id": store.new_id(), "user_id": uid, "eligibility": eligibility, "eligibility_reason": reason, "application_status": ApplicationStatus.NOT_APPLIED, "created_at": now}
    value.pop("source_name", None); store.put("opportunities", value["id"], value); log(uid, task_id, "ELIGIBILITY_CHECKED", "check_eligibility", profile.department, f"{eligibility}: {reason}")
    task = {"id": task_id, "user_id": uid, "status": TaskStatus.COMPLETED, "opportunity_id": value["id"], "created_at": now, "updated_at": now}; store.put("tasks", task_id, task); log(uid, task_id, "COMPLETED", "save_opportunity", value["company"] or "unknown", "Opportunity saved")
    return value

@app.post("/api/notifications/upload", response_model=Opportunity)
async def upload_notification(file: UploadFile = File(...), uid: str = Depends(user_id)):
    if file.content_type not in {"application/pdf", "text/plain", "image/png", "image/jpeg"}: raise HTTPException(415, "Only PDF, text, PNG, and JPEG files are supported")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024: raise HTTPException(413, "File exceeds the 10 MB limit")
    if file.content_type == "application/pdf":
        try:
            import fitz
            text = "\n".join(page.get_text() for page in fitz.open(stream=content, filetype="pdf"))
        except Exception as exc: raise HTTPException(400, f"Could not read PDF: {exc}")
    elif file.content_type.startswith("image/"):
        try:
            import io
            import pytesseract
            from PIL import Image
            tesseract_cmd = os.getenv("TESSERACT_CMD")
            if tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
            text = pytesseract.image_to_string(Image.open(io.BytesIO(content)))
        except pytesseract.TesseractNotFoundError:
            raise HTTPException(503, "OCR is not configured. Install Tesseract OCR and set TESSERACT_CMD in backend/.env.")
        except Exception as exc:
            raise HTTPException(400, f"Could not OCR image: {exc}")
    else: text = content.decode("utf-8", errors="ignore")
    if len(text.strip()) < 20: raise HTTPException(422, "No readable notification text was found")
    return await process_notification(NotificationInput(text=text, source_name=file.filename or "upload"), uid)

@app.post("/api/opportunities/{opportunity_id}/email-draft")
async def email_draft(opportunity_id: str, uid: str = Depends(user_id)):
    opportunity = store.get("opportunities", opportunity_id)
    if not opportunity or opportunity.get("user_id") != uid: raise HTTPException(404, "Opportunity not found")
    task_id = store.new_id(); approval = {"id": store.new_id(), "user_id": uid, "task_id": task_id, "action": "CREATE_EMAIL_DRAFT", "summary": f"Create an application email for {opportunity.get('company')}", "payload": {"opportunity_id": opportunity_id, "to": opportunity.get("application_link")}, "status": "PENDING", "created_at": store.now(), "decided_at": None}
    store.put("approvals", approval["id"], approval); opportunity["application_status"] = ApplicationStatus.DRAFT_READY; store.put("opportunities", opportunity_id, opportunity); log(uid, task_id, "WAITING_APPROVAL", "create_approval_request", approval["summary"], "Approval requested", "PENDING"); return approval

@app.get("/api/approvals", response_model=list[Approval])
async def approvals(uid: str = Depends(user_id)):
    return sorted(store.values("approvals", uid), key=lambda x: x["created_at"], reverse=True)

@app.post("/api/approvals/{approval_id}/decision", response_model=Approval)
async def approval_decision(approval_id: str, decision: ApprovalDecision, uid: str = Depends(user_id)):
    approval = store.get("approvals", approval_id)
    if not approval or approval["user_id"] != uid: raise HTTPException(404, "Approval not found")
    if approval["status"] != "PENDING": raise HTTPException(409, "Approval already decided")
    approval["status"] = decision.decision; approval["decided_at"] = store.now(); store.put("approvals", approval_id, approval); log(uid, approval["task_id"], "APPROVAL_DECIDED", "approval_gate", decision.decision, "Action authorized" if decision.decision == "APPROVE" else "Action rejected", decision.decision)
    task = store.get("tasks", approval["task_id"]) or {"id": approval["task_id"], "user_id": uid}
    task["status"] = TaskStatus.COMPLETED if decision.decision == "APPROVE" else TaskStatus.FAILED
    if decision.decision == "APPROVE" and approval["action"] == "CREATE_EMAIL_DRAFT":
        try:
            draft = create_gmail_draft(approval["payload"], uid)
            approval["execution_status"] = "COMPLETED"
            approval["gmail_draft_id"] = draft.get("id")
            store.put("approvals", approval_id, approval)
            log(uid, approval["task_id"], "EMAIL_DRAFT_CREATED", "gmail_api", approval["summary"], "Gmail draft created")
        except Exception as exc:
            approval["execution_status"] = "FAILED"
            approval["execution_error"] = str(exc)[:300]
            store.put("approvals", approval_id, approval)
            log(uid, approval["task_id"], "EMAIL_DRAFT_FAILED", "gmail_api", approval["summary"], str(exc)[:300], error=str(exc)[:300])
    store.put("tasks", task["id"], task)
    return approval

@app.get("/api/activity", response_model=list[AgentLog])
async def activity(uid: str = Depends(user_id)):
    return sorted(store.values("logs", uid), key=lambda x: x["timestamp"], reverse=True)[:100]

@app.get("/api/dashboard")
async def dashboard(uid: str = Depends(user_id)):
    items = await opportunities(uid); pending = await approvals(uid); logs = await activity(uid)
    cutoff = store.now() + timedelta(days=14)
    return {"total_opportunities": len(items), "eligible": sum(x["eligibility"] == Eligibility.ELIGIBLE for x in items), "ineligible": sum(x["eligibility"] == Eligibility.INELIGIBLE for x in items), "upcoming_deadlines": sum(bool(as_utc(x.get("deadline")) and as_utc(x["deadline"]) <= cutoff) for x in items), "applications_in_progress": sum(x["application_status"] != ApplicationStatus.NOT_APPLIED for x in items), "pending_approvals": sum(x["status"] == "PENDING" for x in pending), "recent_activity": logs[:5]}
