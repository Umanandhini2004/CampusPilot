"""Approval-gated Gmail OAuth and draft integration."""
import base64
import os
from email.mime.text import MIMEText
from urllib.parse import urlencode
import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from ..services.store import store
from ..auth import create_access_token

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_URL = "https://gmail.googleapis.com/gmail/v1/users/me"

class IntegrationNotConfigured(RuntimeError):
    pass

def _config():
    client_id, client_secret, redirect_uri = os.getenv("GOOGLE_CLIENT_ID"), os.getenv("GOOGLE_CLIENT_SECRET"), os.getenv("GOOGLE_REDIRECT_URI")
    if not client_id or not client_secret or not redirect_uri:
        raise IntegrationNotConfigured("Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI in backend/.env")
    return client_id, client_secret, redirect_uri

def authorization_url(user_id: str) -> str:
    client_id, _, redirect_uri = _config()
    state = create_access_token(f"google:{user_id}")
    return AUTH_URL + "?" + urlencode({"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent", "state": state})

def exchange_code(code: str, state_user_id: str):
    client_id, client_secret, redirect_uri = _config()
    response = httpx.post(TOKEN_URL, data={"code": code, "client_id": client_id, "client_secret": client_secret, "redirect_uri": redirect_uri, "grant_type": "authorization_code"}, timeout=20)
    response.raise_for_status()
    token = response.json()
    token["user_id"] = state_user_id
    store.put("google_tokens", state_user_id, token)
    return token

def _credentials(user_id: str) -> Credentials:
    token = store.get("google_tokens", user_id)
    if not token:
        raise IntegrationNotConfigured("Connect your Gmail account before approving an email draft")
    client_id, client_secret, _ = _config()
    credentials = Credentials(token=token.get("access_token"), refresh_token=token.get("refresh_token"), token_uri=TOKEN_URL, client_id=client_id, client_secret=client_secret, scopes=SCOPES)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        token["access_token"] = credentials.token
        token["expiry"] = credentials.expiry
        store.put("google_tokens", user_id, token)
    return credentials

def gmail_connected(user_id: str) -> bool:
    return bool(store.get("google_tokens", user_id))

def create_gmail_draft(payload: dict, user_id: str) -> dict:
    credentials = _credentials(user_id)
    opportunity = store.get("opportunities", payload["opportunity_id"]) or {}
    profile = store.get("students", user_id) or {}
    message = MIMEText(f"Dear Hiring Team,\n\nI am writing to express my interest in the {opportunity.get('role') or 'open position'} opportunity at {opportunity.get('company') or 'your organization'}.\n\nPlease find my profile details in CampusPilot. I would be grateful for the opportunity to be considered.\n\nRegards,\n{profile.get('name', '')}")
    message["Subject"] = f"Application for {opportunity.get('role') or 'the open position'} - {profile.get('name', '')}"
    if payload.get("to") and "@" in payload["to"]:
        message["To"] = payload["to"]
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
    response = httpx.post(f"{GMAIL_URL}/drafts", headers={"Authorization": f"Bearer {credentials.token}"}, json={"message": {"raw": raw}}, timeout=20)
    response.raise_for_status()
    return response.json()

def create_calendar_event(payload: dict) -> dict:
    raise IntegrationNotConfigured("Calendar integration is not configured")
