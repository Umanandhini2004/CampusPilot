# CampusPilot

From placement notifications to completed actions.

CampusPilot is a student placement workspace. It extracts opportunity data, validates it against a student's profile, persists workflow state, requests human approval for consequential actions, and records an audit trail.

## Run locally

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```powershell
cd frontend
npm start
```

Open `http://localhost:3000`. Copy `backend/.env.example` to `backend/.env`, then configure MongoDB Atlas and the JWT secret. The frontend provides registration, login, profile management, opportunity intake, eligibility results, approvals, and activity history.

## Product flow

1. A student registers and completes their profile.
2. The student pastes a placement notification or uploads a file.
3. CampusPilot extracts the company, role, requirements, skills, and deadline.
4. Eligibility is calculated from the saved student profile.
5. The opportunity and audit events are saved to MongoDB.
6. The student can request an application draft.
7. The action appears in Approvals; nothing consequential proceeds until the student approves it.

## Test

```powershell
cd backend
pytest -q
cd ..\frontend
npm run build
```

See [docs/architecture.md](docs/architecture.md) and [docs/api-documentation.md](docs/api-documentation.md).
