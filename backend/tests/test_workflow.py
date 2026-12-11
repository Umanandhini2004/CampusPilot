from fastapi.testclient import TestClient
from uuid import uuid4
from app.main import app

client = TestClient(app)
notification = {"text": "Company: Test Systems\nRole: Backend Intern\nMinimum CGPA: 8.0\nEligible departments: Computer Science\nDeadline: 20 December 2026\nSkills: Python, SQL"}
auth = client.post("/api/auth/register", json={"name": "Test Student", "email": f"test-{uuid4()}@example.com", "password": "password123"}).json()
headers = {"Authorization": f"Bearer {auth['access_token']}"}

def test_health():
    assert client.get("/api/health").status_code == 200

def test_process_and_duplicate():
    first = client.post("/api/notifications/process", json=notification, headers=headers)
    assert first.status_code == 200
    assert first.json()["eligibility"] == "ELIGIBLE"
    assert client.post("/api/notifications/process", json=notification, headers=headers).status_code == 409

def test_approval_requires_decision():
    item = client.get("/api/opportunities", headers=headers).json()[0]
    approval = client.post(f"/api/opportunities/{item['id']}/email-draft", headers=headers)
    assert approval.status_code == 200
    assert approval.json()["status"] == "PENDING"
    decision = client.post(f"/api/approvals/{approval.json()['id']}/decision", json={"decision": "REJECT"}, headers=headers)
    assert decision.status_code == 200
    assert decision.json()["status"] == "REJECT"
