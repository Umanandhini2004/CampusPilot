"""Conservative notification extraction. LLM enrichment can be added behind this boundary."""
from datetime import datetime, timezone
import hashlib, re
from .store import store

def _match(pattern, text, flags=re.I):
    found = re.search(pattern, text, flags)
    return found.group(1).strip() if found else None

def extract_notification(text: str, source_name: str):
    deadline_raw = _match(r"(?:deadline|last date|apply by|registration closes?)\s*[:\-\u2013\u2014]?\s*([A-Za-z0-9, /-]+)", text)
    deadline = None
    if deadline_raw:
        for fmt in ("%d %B %Y", "%d %b %Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                deadline = datetime.strptime(deadline_raw.rstrip("."), fmt).replace(tzinfo=timezone.utc)
                break
            except ValueError:
                pass
    company = _match(r"(?:company|organization|at)\b\s*[:\-]?\s*([A-Z][A-Za-z0-9 &.]{2,60})", text)
    if not company:
        company = _match(r"(?:greetings\s+from|organised\s+by|organized\s+by)\s+([A-Z][A-Za-z0-9 &.-]{2,60})", text)
    role = None
    if re.search(r"job[- ]role assessments?", text, re.I):
        role = "IT and Non-IT Job-Role Assessment"
    if not role:
        role = _match(r"(?:role|position|job title)\s*[:\-]?\s*([^\n]{3,100})", text)
    cgpa_raw = _match(r"(?:minimum\s*)?CGPA\s*[:\-]?\s*(\d+(?:\.\d+)?)", text)
    departments = _match(r"(?:eligible departments?|branches?)\s*[:\-]?\s*([^\n]+)", text)
    skills_raw = _match(r"(?:required skills?|skills?)\s*[:\-]?\s*([^\n]+)", text)
    hash_value = hashlib.sha256(text.encode("utf-8")).hexdigest()
    missing = [name for name, value in (("company", company), ("role", role), ("deadline", deadline)) if value is None]
    return {"company": company, "role": role, "description": text[:2000], "minimum_cgpa": float(cgpa_raw) if cgpa_raw else None,
            "eligible_departments": [x.strip() for x in re.split(r",|/|;", departments or "") if x.strip()],
            "required_skills": [x.strip() for x in re.split(r",|/|;", skills_raw or "") if x.strip()],
            "deadline": deadline, "application_link": _match(r"(https?://\S+)", text), "extraction_confidence": 0.9 if not missing else 0.62,
            "needs_verification": missing, "source_hash": hash_value, "source_name": source_name}
