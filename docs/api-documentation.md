# API quick reference

- `GET /api/health` — liveness and persistence mode.
- `GET /api/dashboard` — summary counts and recent activity.
- `GET /api/profile`, `PUT /api/profile` — student profile.
- `GET /api/opportunities` — user-scoped opportunities.
- `POST /api/notifications/process` — process `{text, source_name}`.
- `POST /api/notifications/upload` — PDF, text, PNG, or JPEG upload (10 MB max).
- `POST /api/opportunities/{id}/email-draft` — create a pending approval.
- `GET /api/approvals` — approval queue.
- `POST /api/approvals/{id}/decision` — `{decision: APPROVE|REJECT}`.
- `GET /api/activity` — audit timeline.
