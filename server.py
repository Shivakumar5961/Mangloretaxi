"""
Mangalore Taxi Corporation - Static + Email OTP Server
Uses Python standard library only (no external pip dependencies).
Supports Brevo (v3/smtp/email) and Resend (emails) APIs for Admin Email OTP.
"""

import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

OTP_TTL_SECONDS = 300  # 5 minutes
RESEND_COOLDOWN_SECONDS = 30
MAX_VERIFY_ATTEMPTS = 5

# In-memory OTP and session stores
OTP_STORE: dict[str, dict] = {}
SESSION_TOKENS: dict[str, float] = {}


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


load_env_file(ENV_PATH)


def get_config() -> dict:
    brevo_key = os.environ.get("BREVO_API_KEY", "").strip()
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    admin_email = os.environ.get("ADMIN_EMAIL", "mangloretaxicorporation23@gmail.com").strip()
    sender_email = os.environ.get("SENDER_EMAIL", admin_email).strip()
    sender_name = os.environ.get("SENDER_NAME", "Mangalore Taxi Corporation").strip()
    provider_pref = os.environ.get("OTP_PROVIDER", "auto").strip().lower()

    provider = "none"
    if provider_pref == "brevo" and brevo_key:
        provider = "brevo"
    elif provider_pref == "resend" and resend_key:
        provider = "resend"
    elif brevo_key:
        provider = "brevo"
    elif resend_key:
        provider = "resend"

    return {
        "provider": provider,
        "brevo_key": brevo_key,
        "resend_key": resend_key,
        "admin_email": admin_email,
        "sender_email": sender_email,
        "sender_name": sender_name,
    }


def mask_email(email: str) -> str:
    if "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[:2] + "*" * min(5, len(local) - 2)
    return f"{masked_local}@{domain}"


def hash_otp(email: str, otp: str) -> str:
    secret = os.environ.get("OTP_SECRET", "mtc-local-otp-secret").encode("utf-8")
    msg = f"{email.lower()}:{otp}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def send_via_brevo(cfg: dict, to_email: str, otp: str) -> tuple[bool, str]:
    payload = {
        "sender": {"name": cfg["sender_name"], "email": cfg["sender_email"]},
        "to": [{"email": to_email}],
        "subject": f"Your Admin Login OTP: {otp}",
        "htmlContent": (
            f"<div style='font-family:sans-serif;max-width:480px;margin:auto;padding:24px;"
            f"border:1px solid #e2e7ea;border-radius:12px'>"
            f"<h2 style='color:#0b1f33;margin-top:0'>Mangalore Taxi Corporation</h2>"
            f"<p>Use this one-time passcode to sign in to the Admin Portal:</p>"
            f"<div style='font-size:32px;font-weight:800;letter-spacing:8px;color:#0b1f33;"
            f"background:#f7f6f2;padding:16px;text-align:center;border-radius:10px;margin:18px 0'>{otp}</div>"
            f"<p style='color:#617384;font-size:13px'>This code expires in 5 minutes. "
            f"If you did not request it, you can ignore this email.</p></div>"
        ),
    }
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": cfg["brevo_key"],
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            if 200 <= resp.status < 300:
                return True, "OTP sent via Brevo."
            return False, f"Brevo returned status {resp.status}."
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")
        return False, f"Brevo API error ({err.code}): {detail[:200]}"
    except Exception as exc:
        return False, f"Brevo request failed: {exc}"


def send_via_resend(cfg: dict, to_email: str, otp: str) -> tuple[bool, str]:
    payload = {
        "from": f"{cfg['sender_name']} <{cfg['sender_email']}>",
        "to": [to_email],
        "subject": f"Your Admin Login OTP: {otp}",
        "html": (
            f"<div style='font-family:sans-serif;max-width:480px;margin:auto;padding:24px;"
            f"border:1px solid #e2e7ea;border-radius:12px'>"
            f"<h2 style='color:#0b1f33;margin-top:0'>Mangalore Taxi Corporation</h2>"
            f"<p>Use this one-time passcode to sign in to the Admin Portal:</p>"
            f"<div style='font-size:32px;font-weight:800;letter-spacing:8px;color:#0b1f33;"
            f"background:#f7f6f2;padding:16px;text-align:center;border-radius:10px;margin:18px 0'>{otp}</div>"
            f"<p style='color:#617384;font-size:13px'>This code expires in 5 minutes. "
            f"If you did not request it, you can ignore this email.</p></div>"
        ),
    }
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg['resend_key']}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            if 200 <= resp.status < 300:
                return True, "OTP sent via Resend."
            return False, f"Resend returned status {resp.status}."
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")
        return False, f"Resend API error ({err.code}): {detail[:200]}"
    except Exception as exc:
        return False, f"Resend request failed: {exc}"


class AppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 32_768:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def do_GET(self) -> None:
        if self.path.split("?")[0] == "/api/admin/config-status":
            cfg = get_config()
            self.send_json(
                200,
                {
                    "provider": cfg["provider"],
                    "configured": cfg["provider"] in ("brevo", "resend"),
                    "masked_admin_email": mask_email(cfg["admin_email"]),
                    "admin_email": cfg["admin_email"],
                },
            )
            return
        super().do_GET()

    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        if path == "/api/admin/send-otp":
            self.handle_send_otp()
            return
        if path == "/api/admin/verify-otp":
            self.handle_verify_otp()
            return
        self.send_json(404, {"error": "Endpoint not found"})

    def handle_send_otp(self) -> None:
        cfg = get_config()
        body = self.read_json()
        requested_email = str(body.get("email") or cfg["admin_email"]).strip().lower()
        allowed_email = cfg["admin_email"].strip().lower()

        if not requested_email or "@" not in requested_email:
            self.send_json(400, {"error": "Please enter a valid admin email address."})
            return

        if requested_email != allowed_email:
            self.send_json(
                403,
                {"error": f"Only the configured admin email ({mask_email(cfg['admin_email'])}) is authorized."},
            )
            return

        now = time.time()
        existing = OTP_STORE.get(requested_email)
        if existing and now - existing["sent_at"] < RESEND_COOLDOWN_SECONDS:
            wait_s = int(RESEND_COOLDOWN_SECONDS - (now - existing["sent_at"])) + 1
            self.send_json(429, {"error": f"Please wait {wait_s}s before requesting another OTP."})
            return

        otp = f"{secrets.randbelow(900000) + 100000}"
        OTP_STORE[requested_email] = {
            "hash": hash_otp(requested_email, otp),
            "expires_at": now + OTP_TTL_SECONDS,
            "sent_at": now,
            "attempts": 0,
        }

        if cfg["provider"] == "brevo":
            ok, msg = send_via_brevo(cfg, requested_email, otp)
            if not ok:
                OTP_STORE.pop(requested_email, None)
                self.send_json(502, {"error": msg})
                return
            self.send_json(
                200,
                {
                    "ok": True,
                    "provider": "brevo",
                    "message": f"6-digit OTP sent to {mask_email(requested_email)} via Brevo.",
                },
            )
            return

        if cfg["provider"] == "resend":
            ok, msg = send_via_resend(cfg, requested_email, otp)
            if not ok:
                OTP_STORE.pop(requested_email, None)
                self.send_json(502, {"error": msg})
                return
            self.send_json(
                200,
                {
                    "ok": True,
                    "provider": "resend",
                    "message": f"6-digit OTP sent to {mask_email(requested_email)} via Resend.",
                },
            )
            return

        # No API key configured yet: log to terminal for local testing
        print(f"[DEV OTP] Email={requested_email} OTP={otp} (Configure BREVO_API_KEY or RESEND_API_KEY in .env for real email)")
        self.send_json(
            200,
            {
                "ok": True,
                "provider": "local-dev",
                "dev_otp": otp,
                "message": "No Brevo/Resend key in .env yet — generated local test OTP.",
            },
        )

    def handle_verify_otp(self) -> None:
        cfg = get_config()
        body = self.read_json()
        email = str(body.get("email") or cfg["admin_email"]).strip().lower()
        otp = str(body.get("otp") or "").strip()

        record = OTP_STORE.get(email)
        if not record:
            self.send_json(400, {"error": "No active OTP found. Please request a new code."})
            return

        if time.time() > record["expires_at"]:
            OTP_STORE.pop(email, None)
            self.send_json(400, {"error": "OTP expired. Please request a new code."})
            return

        if record["attempts"] >= MAX_VERIFY_ATTEMPTS:
            OTP_STORE.pop(email, None)
            self.send_json(429, {"error": "Too many failed attempts. Please request a new OTP."})
            return

        record["attempts"] += 1
        if not hmac.compare_digest(record["hash"], hash_otp(email, otp)):
            remaining = MAX_VERIFY_ATTEMPTS - record["attempts"]
            self.send_json(401, {"error": f"Invalid OTP. {remaining} attempt(s) left."})
            return

        OTP_STORE.pop(email, None)
        token = secrets.token_urlsafe(24)
        SESSION_TOKENS[token] = time.time() + 3600 * 8
        self.send_json(200, {"ok": True, "token": token})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    print(f"Mangalore Taxi Corporation server running at http://127.0.0.1:{port}")
    server.serve_forever()
