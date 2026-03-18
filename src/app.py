"""Slalom Capabilities Management System API.

This FastAPI app supports:
- capability browsing for all consultants
- practice lead authentication and session management
- role-based controls for capability management
- consultant registration requests with approval workflow
- basic audit logging for sensitive actions
"""

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="Slalom Capabilities Management API",
              description="API for managing consulting capabilities and consultant expertise")

# Mount the static files directory
current_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=os.path.join(Path(__file__).parent,
          "static")), name="static")

PRACTICE_LEADS_PATH = current_dir / "practice_leads.json"
SESSION_TTL_HOURS = 8


class LoginRequest(BaseModel):
    username: str
    password: str


class RegistrationRequest(BaseModel):
    email: str


class DecisionRequest(BaseModel):
    reason: Optional[str] = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str, salt_hex: str) -> str:
    """Hash password using PBKDF2-HMAC-SHA256 with fixed iterations."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        200000,
    ).hex()


def load_practice_leads() -> dict:
    if not PRACTICE_LEADS_PATH.exists():
        raise RuntimeError("Missing practice_leads.json configuration file")

    with PRACTICE_LEADS_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if "practice_leads" not in data or not isinstance(data["practice_leads"], list):
        raise RuntimeError("practice_leads.json must contain a practice_leads list")

    users = {}
    for user in data["practice_leads"]:
        username = user.get("username")
        if not username:
            continue
        users[username] = user
    return users


practice_leads = load_practice_leads()
sessions = {}
pending_registrations = []
registration_counter = 1
audit_log = []


def log_audit(action: str, actor: str, target: str, status: str, details: Optional[dict] = None) -> None:
    audit_log.append(
        {
            "timestamp": utc_now().isoformat(),
            "action": action,
            "actor": actor,
            "target": target,
            "status": status,
            "details": details or {},
        }
    )


def cleanup_expired_sessions() -> None:
    now = utc_now()
    expired_tokens = [
        token
        for token, session in sessions.items()
        if datetime.fromisoformat(session["expires_at"]) <= now
    ]
    for token in expired_tokens:
        sessions.pop(token, None)


def get_current_practice_lead(
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
) -> dict:
    cleanup_expired_sessions()

    if not x_session_token or x_session_token not in sessions:
        raise HTTPException(status_code=401, detail="Practice lead authentication required")

    session = sessions[x_session_token]
    username = session["username"]
    user = practice_leads.get(username)

    if not user:
        sessions.pop(x_session_token, None)
        raise HTTPException(status_code=401, detail="Invalid session")

    return {
        "token": x_session_token,
        "username": username,
        "role": session["role"],
        "practice_areas": user.get("practice_areas", []),
        "approval_workflows": user.get("approval_workflows", []),
    }


def ensure_practice_area_access(user: dict, capability_name: str) -> None:
    if capability_name not in capabilities:
        raise HTTPException(status_code=404, detail="Capability not found")

    capability_area = capabilities[capability_name].get("practice_area")
    allowed_areas = user.get("practice_areas", [])

    if "*" in allowed_areas or capability_area in allowed_areas:
        return

    raise HTTPException(
        status_code=403,
        detail=f"You do not have permission to manage {capability_area} capabilities",
    )

# In-memory capabilities database
capabilities = {
    "Cloud Architecture": {
        "description": "Design and implement scalable cloud solutions using AWS, Azure, and GCP",
        "practice_area": "Technology",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["AWS Solutions Architect", "Azure Architect Expert"],
        "industry_verticals": ["Healthcare", "Financial Services", "Retail"],
        "capacity": 40,  # hours per week available across team
        "consultants": ["alice.smith@slalom.com", "bob.johnson@slalom.com"]
    },
    "Data Analytics": {
        "description": "Advanced data analysis, visualization, and machine learning solutions",
        "practice_area": "Technology", 
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["Tableau Desktop Specialist", "Power BI Expert", "Google Analytics"],
        "industry_verticals": ["Retail", "Healthcare", "Manufacturing"],
        "capacity": 35,
        "consultants": ["emma.davis@slalom.com", "sophia.wilson@slalom.com"]
    },
    "DevOps Engineering": {
        "description": "CI/CD pipeline design, infrastructure automation, and containerization",
        "practice_area": "Technology",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"], 
        "certifications": ["Docker Certified Associate", "Kubernetes Admin", "Jenkins Certified"],
        "industry_verticals": ["Technology", "Financial Services"],
        "capacity": 30,
        "consultants": ["john.brown@slalom.com", "olivia.taylor@slalom.com"]
    },
    "Digital Strategy": {
        "description": "Digital transformation planning and strategic technology roadmaps",
        "practice_area": "Strategy",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["Digital Transformation Certificate", "Agile Certified Practitioner"],
        "industry_verticals": ["Healthcare", "Financial Services", "Government"],
        "capacity": 25,
        "consultants": ["liam.anderson@slalom.com", "noah.martinez@slalom.com"]
    },
    "Change Management": {
        "description": "Organizational change leadership and adoption strategies",
        "practice_area": "Operations",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["Prosci Certified", "Lean Six Sigma Black Belt"],
        "industry_verticals": ["Healthcare", "Manufacturing", "Government"],
        "capacity": 20,
        "consultants": ["ava.garcia@slalom.com", "mia.rodriguez@slalom.com"]
    },
    "UX/UI Design": {
        "description": "User experience design and digital product innovation",
        "practice_area": "Technology",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["Adobe Certified Expert", "Google UX Design Certificate"],
        "industry_verticals": ["Retail", "Healthcare", "Technology"],
        "capacity": 30,
        "consultants": ["amelia.lee@slalom.com", "harper.white@slalom.com"]
    },
    "Cybersecurity": {
        "description": "Information security strategy, risk assessment, and compliance",
        "practice_area": "Technology",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["CISSP", "CISM", "CompTIA Security+"],
        "industry_verticals": ["Financial Services", "Healthcare", "Government"],
        "capacity": 25,
        "consultants": ["ella.clark@slalom.com", "scarlett.lewis@slalom.com"]
    },
    "Business Intelligence": {
        "description": "Enterprise reporting, data warehousing, and business analytics",
        "practice_area": "Technology",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["Microsoft BI Certification", "Qlik Sense Certified"],
        "industry_verticals": ["Retail", "Manufacturing", "Financial Services"],
        "capacity": 35,
        "consultants": ["james.walker@slalom.com", "benjamin.hall@slalom.com"]
    },
    "Agile Coaching": {
        "description": "Agile transformation and team coaching for scaled delivery",
        "practice_area": "Operations",
        "skill_levels": ["Emerging", "Proficient", "Advanced", "Expert"],
        "certifications": ["Certified Scrum Master", "SAFe Agilist", "ICAgile Certified"],
        "industry_verticals": ["Technology", "Financial Services", "Healthcare"],
        "capacity": 20,
        "consultants": ["charlotte.young@slalom.com", "henry.king@slalom.com"]
    }
}


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/capabilities")
def get_capabilities():
    return capabilities


@app.post("/auth/login")
def login(payload: LoginRequest):
    user = practice_leads.get(payload.username)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    expected_hash = user.get("password_hash", "")
    salt = user.get("salt", "")
    if not expected_hash or not salt:
        raise HTTPException(status_code=500, detail="Practice lead configuration is invalid")

    provided_hash = hash_password(payload.password, salt)
    if not hmac.compare_digest(expected_hash, provided_hash):
        log_audit("login", payload.username, "auth", "failed")
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = secrets.token_urlsafe(32)
    expires_at = utc_now() + timedelta(hours=SESSION_TTL_HOURS)
    sessions[token] = {
        "username": payload.username,
        "role": user.get("role", "practice_lead"),
        "created_at": utc_now().isoformat(),
        "expires_at": expires_at.isoformat(),
    }
    log_audit("login", payload.username, "auth", "success")

    return {
        "token": token,
        "user": {
            "username": payload.username,
            "role": user.get("role", "practice_lead"),
            "practice_areas": user.get("practice_areas", []),
            "approval_workflows": user.get("approval_workflows", []),
        },
        "expires_at": expires_at.isoformat(),
    }


@app.post("/auth/logout")
def logout(user: dict = Depends(get_current_practice_lead)):
    sessions.pop(user["token"], None)
    log_audit("logout", user["username"], "auth", "success")
    return {"message": "Logged out successfully"}


@app.get("/auth/me")
def me(user: dict = Depends(get_current_practice_lead)):
    return {
        "authenticated": True,
        "user": {
            "username": user["username"],
            "role": user["role"],
            "practice_areas": user.get("practice_areas", []),
            "approval_workflows": user.get("approval_workflows", []),
        },
    }


@app.post("/capabilities/{capability_name}/request-registration")
def request_registration(capability_name: str, payload: RegistrationRequest):
    global registration_counter

    if capability_name not in capabilities:
        raise HTTPException(status_code=404, detail="Capability not found")

    capability = capabilities[capability_name]
    email = payload.email.strip().lower()
    if email in capability["consultants"]:
        raise HTTPException(status_code=400, detail="Consultant is already registered for this capability")

    duplicate_request = next(
        (
            request
            for request in pending_registrations
            if request["email"] == email
            and request["capability_name"] == capability_name
            and request["status"] == "pending"
        ),
        None,
    )
    if duplicate_request:
        raise HTTPException(status_code=400, detail="A pending request already exists for this consultant")

    request_record = {
        "id": registration_counter,
        "email": email,
        "capability_name": capability_name,
        "practice_area": capability.get("practice_area"),
        "status": "pending",
        "created_at": utc_now().isoformat(),
        "reviewed_by": None,
        "reviewed_at": None,
        "reason": None,
    }
    pending_registrations.append(request_record)
    registration_counter += 1

    log_audit("registration_request", email, capability_name, "pending")
    return {"message": "Registration request submitted for practice lead approval", "request": request_record}


@app.get("/registrations/pending")
def get_pending_registrations(user: dict = Depends(get_current_practice_lead)):
    allowed_areas = user.get("practice_areas", [])
    visible = [
        request
        for request in pending_registrations
        if request["status"] == "pending"
        and ("*" in allowed_areas or request.get("practice_area") in allowed_areas)
    ]
    return {"items": visible}


@app.post("/registrations/{request_id}/approve")
def approve_registration(request_id: int, user: dict = Depends(get_current_practice_lead)):
    request = next((item for item in pending_registrations if item["id"] == request_id), None)
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    if request["status"] != "pending":
        raise HTTPException(status_code=400, detail="Request has already been reviewed")

    ensure_practice_area_access(user, request["capability_name"])
    capability = capabilities[request["capability_name"]]

    if request["email"] not in capability["consultants"]:
        capability["consultants"].append(request["email"])

    request["status"] = "approved"
    request["reviewed_by"] = user["username"]
    request["reviewed_at"] = utc_now().isoformat()

    log_audit("registration_approval", user["username"], request["capability_name"], "approved", {
        "email": request["email"],
        "request_id": request_id,
    })
    return {"message": f"Approved registration for {request['email']} in {request['capability_name']}"}


@app.post("/registrations/{request_id}/reject")
def reject_registration(request_id: int, payload: DecisionRequest, user: dict = Depends(get_current_practice_lead)):
    request = next((item for item in pending_registrations if item["id"] == request_id), None)
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    if request["status"] != "pending":
        raise HTTPException(status_code=400, detail="Request has already been reviewed")

    ensure_practice_area_access(user, request["capability_name"])

    request["status"] = "rejected"
    request["reviewed_by"] = user["username"]
    request["reviewed_at"] = utc_now().isoformat()
    request["reason"] = payload.reason

    log_audit("registration_approval", user["username"], request["capability_name"], "rejected", {
        "email": request["email"],
        "request_id": request_id,
        "reason": payload.reason,
    })
    return {"message": f"Rejected registration request for {request['email']}"}


@app.get("/audit-log")
def get_audit_log(user: dict = Depends(get_current_practice_lead)):
    return {"items": audit_log[-100:], "viewer": user["username"]}


@app.post("/capabilities/{capability_name}/register")
def register_for_capability(
    capability_name: str,
    payload: RegistrationRequest,
    user: dict = Depends(get_current_practice_lead),
):
    """Register a consultant for a capability (practice lead only)."""
    ensure_practice_area_access(user, capability_name)

    # Get the specific capability
    capability = capabilities[capability_name]

    email = payload.email.strip().lower()

    if email in capability["consultants"]:
        raise HTTPException(
            status_code=400,
            detail="Consultant is already registered for this capability"
        )

    # Add consultant
    capability["consultants"].append(email)
    log_audit("register", user["username"], capability_name, "success", {"email": email})
    return {"message": f"Registered {email} for {capability_name}"}


@app.delete("/capabilities/{capability_name}/unregister")
def unregister_from_capability(
    capability_name: str,
    email: str,
    user: dict = Depends(get_current_practice_lead),
):
    """Unregister a consultant from a capability (practice lead only)."""
    ensure_practice_area_access(user, capability_name)

    # Get the specific capability
    capability = capabilities[capability_name]
    email = email.strip().lower()

    # Validate consultant is registered
    if email not in capability["consultants"]:
        raise HTTPException(
            status_code=400,
            detail="Consultant is not registered for this capability"
        )

    # Remove consultant
    capability["consultants"].remove(email)
    log_audit("unregister", user["username"], capability_name, "success", {"email": email})
    return {"message": f"Unregistered {email} from {capability_name}"}
