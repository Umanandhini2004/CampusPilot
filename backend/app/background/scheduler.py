"""Periodic deadline monitor with idempotent, audit-only notifications."""
from datetime import timedelta, timezone
from apscheduler.schedulers.background import BackgroundScheduler
from app.services.store import store

scheduler = BackgroundScheduler(timezone="UTC")

def check_deadlines():
    now = store.now()
    for opportunity in list(store.memory["opportunities"].values()):
        deadline = opportunity.get("deadline")
        if deadline and deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        if not deadline or not (now <= deadline <= now + timedelta(days=7)):
            continue
        marker = f"deadline:{opportunity['id']}:{deadline.date()}"
        if not any(log.get("input_summary") == marker for log in store.memory["logs"].values()):
            store.append_log({"id": store.new_id(), "user_id": opportunity["user_id"], "task_id": store.new_id(), "step": "DEADLINE_MONITOR", "tool": "deadline_scheduler", "input_summary": marker, "result": f"Deadline approaching for {opportunity.get('company') or 'opportunity'}", "approval_status": None, "error": None, "timestamp": now})

def start_scheduler():
    if not scheduler.running:
        scheduler.add_job(check_deadlines, "interval", minutes=15, id="deadline-monitor", replace_existing=True, max_instances=1, coalesce=True)
        scheduler.start()

def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
