# CampusPilot architecture

The application is split into a React client and a FastAPI service. The service owns authorization, validation, persistence, eligibility rules, approvals, and audit logs. Notification contents are untrusted input; the extractor only returns structured fields and never executes instructions from the source document.

The workflow is:

`notification -> extraction -> validation -> deterministic eligibility -> persistence -> approval gate -> confirmed external adapter -> audit log`

MongoDB Atlas is used when `MONGODB_URI` is configured. Gmail and Calendar adapters refuse to run unless OAuth configuration is present, and approval endpoints are the only path that can authorize them.

Authentication uses a bcrypt-hashed password and a signed JWT bearer token. Every student-facing endpoint derives its user identity from that token; clients cannot choose another user's identity through a request header.
