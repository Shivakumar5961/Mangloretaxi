"""
Mangalore Taxi Corporation - Static + Email OTP + Supabase Server
Uses Python standard library only (no external pip dependencies).
Supports:
- Brevo (v3/smtp/email) and Resend (emails) APIs for Admin Email OTP
- Supabase REST API for live bookings & enquiries (with local JSON fallback)
"""

import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
DATA_DIR = BASE_DIR / "data"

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
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()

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
        "supabase_url": supabase_url,
        "supabase_key": supabase_key,
        "supabase_enabled": bool(supabase_url and supabase_key),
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


def supabase_request(cfg: dict, method: str, endpoint: str, payload: dict | list | None = None) -> tuple[bool, object]:
    url = f"{cfg['supabase_url']}/rest/v1/{endpoint}"
    headers = {
        "apikey": cfg["supabase_key"],
        "Authorization": f"Bearer {cfg['supabase_key']}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8", errors="ignore").strip()
            return True, (json.loads(raw) if raw else [])
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")
        return False, f"Supabase error ({err.code}): {detail[:240]}"
    except Exception as exc:
        return False, f"Supabase request failed: {exc}"


def local_read(filename: str) -> list:
    path = DATA_DIR / filename
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def local_write(filename: str, rows: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / filename
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def booking_to_db(b: dict) -> dict:
    return {
        "ref_id": b["refId"],
        "status": b.get("status", "Pending"),
        "customer_name": b.get("customer_name", ""),
        "phone": b.get("phone", ""),
        "email": b.get("email", ""),
        "trip_type": b.get("trip_type", ""),
        "pickup": b.get("pickup", ""),
        "drop_location": b.get("drop", ""),
        "travel_date": b.get("travel_date", ""),
        "pickup_time": b.get("pickup_time", ""),
        "vehicle": b.get("vehicle", ""),
        "passengers": str(b.get("passengers", "1")),
        "luggage": b.get("luggage", ""),
        "rental_duration": b.get("rental_duration", ""),
        "additional_requirements": b.get("additional_requirements", ""),
        "special_instructions": b.get("special_instructions", ""),
    }


def db_to_booking(row: dict) -> dict:
    return {
        "refId": row.get("ref_id", ""),
        "status": row.get("status", "Pending"),
        "customer_name": row.get("customer_name", ""),
        "phone": row.get("phone", ""),
        "email": row.get("email", ""),
        "trip_type": row.get("trip_type", ""),
        "pickup": row.get("pickup", ""),
        "drop": row.get("drop_location", ""),
        "travel_date": row.get("travel_date", ""),
        "pickup_time": row.get("pickup_time", ""),
        "vehicle": row.get("vehicle", ""),
        "passengers": row.get("passengers", "1"),
        "luggage": row.get("luggage", ""),
        "rental_duration": row.get("rental_duration", ""),
        "additional_requirements": row.get("additional_requirements", ""),
        "special_instructions": row.get("special_instructions", ""),
        "createdAt": row.get("created_at", ""),
    }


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
        if length <= 0 or length > 65_536:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def require_admin(self) -> bool:
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.startswith("Bearer ") else ""
        expiry = SESSION_TOKENS.get(token)
        if not expiry or time.time() > expiry:
            SESSION_TOKENS.pop(token, None)
            self.send_json(401, {"error": "Unauthorized. Please verify your Email OTP again."})
            return False
        return True

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/api/admin/config-status":
            cfg = get_config()
            self.send_json(
                200,
                {
                    "provider": cfg["provider"],
                    "configured": cfg["provider"] in ("brevo", "resend"),
                    "supabase_enabled": cfg["supabase_enabled"],
                    "masked_admin_email": mask_email(cfg["admin_email"]),
                    "admin_email": cfg["admin_email"],
                },
            )
            return

        if path == "/api/admin/bookings":
            if not self.require_admin():
                return
            cfg = get_config()
            if cfg["supabase_enabled"]:
                ok, result = supabase_request(cfg, "GET", "bookings?select=*&order=created_at.desc&limit=200")
                if not ok:
                    self.send_json(502, {"error": result})
                    return
                self.send_json(200, {"bookings": [db_to_booking(r) for r in result], "storage": "supabase"})
            else:
                self.send_json(200, {"bookings": local_read("bookings.json"), "storage": "local"})
            return

        if path == "/api/admin/enquiries":
            if not self.require_admin():
                return
            cfg = get_config()
            if cfg["supabase_enabled"]:
                ok, result = supabase_request(cfg, "GET", "enquiries?select=*&order=created_at.desc&limit=200")
                if not ok:
                    self.send_json(502, {"error": result})
                    return
                rows = [
                    {
                        "id": r.get("id", ""),
                        "name": r.get("name", ""),
                        "contact": r.get("contact", ""),
                        "message": r.get("message", ""),
                        "createdAt": r.get("created_at", ""),
                    }
                    for r in result
                ]
                self.send_json(200, {"enquiries": rows, "storage": "supabase"})
            else:
                self.send_json(200, {"enquiries": local_read("enquiries.json"), "storage": "local"})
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
        if path == "/api/bookings":
            self.handle_create_booking()
            return
        if path == "/api/enquiries":
            self.handle_create_enquiry()
            return
        self.send_json(404, {"error": "Endpoint not found"})

    def do_PATCH(self) -> None:
        path = self.path.split("?")[0]
        if path.startswith("/api/admin/bookings/"):
            if not self.require_admin():
                return
            ref_id = urllib.parse.unquote(path.removeprefix("/api/admin/bookings/")).strip()
            body = self.read_json()
            status = str(body.get("status", "")).strip()
            if status not in ("Pending", "Confirmed", "Completed", "Cancelled"):
                self.send_json(400, {"error": "Invalid booking status."})
                return
            cfg = get_config()
            if cfg["supabase_enabled"]:
                encoded = urllib.parse.quote(ref_id, safe="")
                ok, result = supabase_request(
                    cfg, "PATCH", f"bookings?ref_id=eq.{encoded}", {"status": status}
                )
                if not ok:
                    self.send_json(502, {"error": result})
                    return
                self.send_json(200, {"ok": True, "storage": "supabase"})
            else:
                rows = [
                    {**r, "status": status} if r.get("refId") == ref_id else r
                    for r in local_read("bookings.json")
                ]
                local_write("bookings.json", rows)
                self.send_json(200, {"ok": True, "storage": "local"})
            return
        self.send_json(404, {"error": "Endpoint not found"})

    def do_DELETE(self) -> None:
        path = self.path.split("?")[0]
        if path.startswith("/api/admin/bookings/"):
            if not self.require_admin():
                return
            ref_id = urllib.parse.unquote(path.removeprefix("/api/admin/bookings/")).strip()
            cfg = get_config()
            if cfg["supabase_enabled"]:
                encoded = urllib.parse.quote(ref_id, safe="")
                ok, result = supabase_request(cfg, "DELETE", f"bookings?ref_id=eq.{encoded}")
                if not ok:
                    self.send_json(502, {"error": result})
                    return
                self.send_json(200, {"ok": True, "storage": "supabase"})
            else:
                rows = [r for r in local_read("bookings.json") if r.get("refId") != ref_id]
                local_write("bookings.json", rows)
                self.send_json(200, {"ok": True, "storage": "local"})
            return

        if path.startswith("/api/admin/enquiries/"):
            if not self.require_admin():
                return
            enq_id = urllib.parse.unquote(path.removeprefix("/api/admin/enquiries/")).strip()
            cfg = get_config()
            if cfg["supabase_enabled"]:
                encoded = urllib.parse.quote(enq_id, safe="")
                ok, result = supabase_request(cfg, "DELETE", f"enquiries?id=eq.{encoded}")
                if not ok:
                    self.send_json(502, {"error": result})
                    return
                self.send_json(200, {"ok": True, "storage": "supabase"})
            else:
                rows = [r for r in local_read("enquiries.json") if r.get("id") != enq_id]
                local_write("enquiries.json", rows)
                self.send_json(200, {"ok": True, "storage": "local"})
            return

        self.send_json(404, {"error": "Endpoint not found"})

    def handle_create_booking(self) -> None:
        body = self.read_json()
        required = ("customer_name", "phone", "trip_type", "pickup", "drop", "travel_date", "pickup_time", "vehicle")
        if any(not str(body.get(k, "")).strip() for k in required):
            self.send_json(400, {"error": "Missing required booking fields."})
            return

        ref_id = str(body.get("refId") or f"MTC-{time.strftime('%Y')}-{secrets.randbelow(9000) + 1000}").strip()
        record = {
            "refId": ref_id,
            "status": str(body.get("status") or "Pending"),
            "customer_name": str(body.get("customer_name", "")).strip(),
            "phone": str(body.get("phone", "")).strip(),
            "email": str(body.get("email", "")).strip(),
            "trip_type": str(body.get("trip_type", "")).strip(),
            "pickup": str(body.get("pickup", "")).strip(),
            "drop": str(body.get("drop", "")).strip(),
            "travel_date": str(body.get("travel_date", "")).strip(),
            "pickup_time": str(body.get("pickup_time", "")).strip(),
            "vehicle": str(body.get("vehicle", "")).strip(),
            "passengers": str(body.get("passengers", "1")).strip(),
            "luggage": str(body.get("luggage", "")).strip(),
            "rental_duration": str(body.get("rental_duration", "")).strip(),
            "additional_requirements": str(body.get("additional_requirements", "")).strip(),
            "special_instructions": str(body.get("special_instructions", "")).strip(),
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

        cfg = get_config()
        if cfg["supabase_enabled"]:
            ok, result = supabase_request(cfg, "POST", "bookings", booking_to_db(record))
            if not ok:
                self.send_json(502, {"error": result})
                return
            self.send_json(201, {"ok": True, "refId": ref_id, "storage": "supabase"})
            return

        rows = local_read("bookings.json")
        rows.insert(0, record)
        local_write("bookings.json", rows[:200])
        self.send_json(201, {"ok": True, "refId": ref_id, "storage": "local"})

    def handle_create_enquiry(self) -> None:
        body = self.read_json()
        name = str(body.get("name", "")).strip()
        contact = str(body.get("contact", "")).strip()
        message = str(body.get("message", "")).strip()
        if not (name and contact and message):
            self.send_json(400, {"error": "Name, contact, and message are required."})
            return

        enq_id = str(body.get("id") or f"ENQ-{secrets.randbelow(9000) + 1000}").strip()
        record = {
            "id": enq_id,
            "name": name,
            "contact": contact,
            "message": message,
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

        cfg = get_config()
        if cfg["supabase_enabled"]:
            ok, result = supabase_request(
                cfg, "POST", "enquiries", {"id": enq_id, "name": name, "contact": contact, "message": message}
            )
            if not ok:
                self.send_json(502, {"error": result})
                return
            self.send_json(201, {"ok": True, "id": enq_id, "storage": "supabase"})
            return

        rows = local_read("enquiries.json")
        rows.insert(0, record)
        local_write("enquiries.json", rows[:200])
        self.send_json(201, {"ok": True, "id": enq_id, "storage": "local"})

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
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer((host, port), AppHandler)
    print(f"Mangalore Taxi Corporation server running at http://{host}:{port}")
    server.serve_forever()
