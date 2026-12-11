"""Deterministic eligibility rules. The LLM is never the source of this decision."""
from app.schemas import Eligibility, StudentProfile

def check_eligibility(opportunity: dict, profile: StudentProfile):
    reasons = []
    if opportunity.get("minimum_cgpa") is None:
        reasons.append("Minimum CGPA is missing and needs verification.")
    elif profile.current_cgpa < opportunity["minimum_cgpa"]:
        return Eligibility.INELIGIBLE, f"CGPA {profile.current_cgpa} is below the required {opportunity['minimum_cgpa']}."
    if opportunity.get("max_backlogs") is not None and profile.active_backlogs > opportunity["max_backlogs"]:
        return Eligibility.INELIGIBLE, f"You have {profile.active_backlogs} active backlogs; maximum allowed is {opportunity['max_backlogs']}."
    departments = [x.lower() for x in opportunity.get("eligible_departments", [])]
    if departments and not any(x in profile.department.lower() for x in departments):
        return Eligibility.INELIGIBLE, f"Department {profile.department} is not in the eligible departments."
    if reasons:
        return Eligibility.NEEDS_VERIFICATION, " ".join(reasons)
    return Eligibility.ELIGIBLE, "CGPA, department, and backlog requirements match your student profile."
