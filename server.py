
"""
Mangalore Taxi Corporation - Password Login + Password Reset + Supabase Server
Python standard library only.
Supports:
- Admin email and password login
- Forgot password through Brevo or Resend
- One-time password reset links
- Change password
- Supabase REST API for bookings and enquiries
- Local JSON fallback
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
AUTH_FILE = DATA_DIR / "admin_auth.json"

SESSION_TTL = 28800
RESET_TTL = 1800
MAX_PASSWORD_LENGTH = 128

SESSION_TOKENS: dict[str, float] = {}
RESET_TOKENS: dict[str, dict] = {}


# =========================================================
# ENVIRONMENT CONFIGURATION
# =========================================================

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

    admin_email = os.environ.get(
        "ADMIN_EMAIL",
        "mangloretaxicorporation23@gmail.com"
    ).strip()

    sender_email = os.environ.get("SENDER_EMAIL", admin_email).strip()
    sender_name = os.environ.get(
        "SENDER_NAME",
        "Mangalore Taxi Corporation"
    ).strip()

    provider_pref = os.environ.get(
        "OTP_PROVIDER", "auto"
    ).strip().lower()

    supabase_url = os.environ.get(
        "SUPABASE_URL", ""
    ).strip().rstrip("/")

    supabase_key = os.environ.get(
        "SUPABASE_SERVICE_ROLE_KEY", ""
    ).strip()

    provider = "none"

    if provider_pref == "brevo" and brevo_key:
        provider = "brevo"
    elif provider_pref == "resend" and resend_key:
        provider = "resend"
    elif provider_pref == "auto":
        if brevo_key:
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


# =========================================================
# PASSWORD SECURITY
# =========================================================

def hash_password(password: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        310000
    )

    return {
        "salt": salt.hex(),
        "hash": digest.hex()
    }


def verify_password(password: str, stored: dict) -> bool:
    try:
        salt = bytes.fromhex(stored["salt"])
        expected = bytes.fromhex(stored["hash"])

        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            310000
        )

        return hmac.compare_digest(actual, expected)

    except (KeyError, ValueError, TypeError):
        return False


def load_admin_auth() -> dict:
    if AUTH_FILE.exists():
        try:
            return json.loads(
                AUTH_FILE.read_text(encoding="utf-8")
            )
        except (ValueError, OSError):
            raise RuntimeError(
                "Admin authentication file is damaged."
            )

    initial_password = os.environ.get("ADMIN_PASSWORD", "")

    if len(initial_password) < 12:
        raise RuntimeError(
            "Set ADMIN_PASSWORD in your .env file. "
            "Use at least 12 characters."
        )

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    auth = {
        "email": os.environ.get(
            "ADMIN_EMAIL",
            "mangloretaxicorporation23@gmail.com"
        ).strip().lower(),

        "password": hash_password(initial_password)
    }

    AUTH_FILE.write_text(
        json.dumps(auth, indent=2),
        encoding="utf-8"
    )

    try:
        os.chmod(AUTH_FILE, 0o600)
    except OSError:
        pass

    return auth


def save_admin_auth(auth: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    temp_file = AUTH_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(auth, indent=2),
        encoding="utf-8"
    )

    os.replace(temp_file, AUTH_FILE)

    try:
        os.chmod(AUTH_FILE, 0o600)
    except OSError:
        pass


# =========================================================
# EMAIL FUNCTIONS
# =========================================================

def send_password_reset_email(
    cfg: dict,
    to_email: str,
    reset_url: str
) -> tuple[bool, str]:

    subject = "Reset your MTC Admin Password"

    html_content = f"""
    <div style="font-family:Arial,sans-serif;
                max-width:480px;margin:auto;padding:24px;
                border:1px solid #e2e7ea;border-radius:12px">

        <h2 style="color:#0b1f33">
            Mangalore Taxi Corporation
        </h2>

        <p>You requested to reset your Admin Portal password.</p>

        <p>
            <a href="{reset_url}"
               style="display:inline-block;padding:12px 20px;
               background:#102b45;color:white;
               text-decoration:none;border-radius:6px">
                Reset Password
            </a>
        </p>

        <p>This link expires in 30 minutes and can only be used once.</p>

        <p>If you did not request this, ignore this email.</p>
    </div>
    """

    if cfg["provider"] == "brevo":

        payload = {
            "sender": {
                "name": cfg["sender_name"],
                "email": cfg["sender_email"]
            },
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": html_content
        }

        url = "https://api.brevo.com/v3/smtp/email"

        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": cfg["brevo_key"]
        }

    elif cfg["provider"] == "resend":

        payload = {
            "from": (
                f"{cfg['sender_name']} "
                f"<{cfg['sender_email']}>"
            ),
            "to": [to_email],
            "subject": subject,
            "html": html_content
        }

        url = "https://api.resend.com/emails"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg['resend_key']}"
        }

    else:
        return False, "Email provider is not configured."

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            if 200 <= response.status < 300:
                return True, "Email sent successfully."

            return False, f"Email provider returned {response.status}."

    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")
        return False, f"Email provider error ({err.code}): {detail[:200]}"

    except Exception as exc:
        return False, f"Email request failed: {exc}"


# =========================================================
# SUPABASE
# =========================================================

def supabase_request(
    cfg: dict,
    method: str,
    endpoint: str,
    payload: dict | list | None = None
) -> tuple[bool, object]:

    url = f"{cfg['supabase_url']}/rest/v1/{endpoint}"

    headers = {
        "apikey": cfg["supabase_key"],
        "Authorization": f"Bearer {cfg['supabase_key']}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

    data = (
        json.dumps(payload).encode("utf-8")
        if payload is not None else None
    )

    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode(
                "utf-8", errors="ignore"
            ).strip()

            return True, json.loads(raw) if raw else []

    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="ignore")
        return False, f"Supabase error ({err.code}): {detail[:240]}"

    except Exception as exc:
        return False, f"Supabase request failed: {exc}"


# =========================================================
# LOCAL STORAGE
# =========================================================

def local_read(filename: str) -> list:
    path = DATA_DIR / filename

    if not path.exists():
        return []

    try:
        result = json.loads(
            path.read_text(encoding="utf-8")
        )
        return result if isinstance(result, list) else []

    except Exception:
        return []


def local_write(filename: str, rows: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    path = DATA_DIR / filename

    path.write_text(
        json.dumps(rows, indent=2),
        encoding="utf-8"
    )


# =========================================================
# BOOKING CONVERSION
# =========================================================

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
        "additional_requirements": b.get(
            "additional_requirements", ""
        ),
        "special_instructions": b.get(
            "special_instructions", ""
        ),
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
        "additional_requirements": row.get(
            "additional_requirements", ""
        ),
        "special_instructions": row.get(
            "special_instructions", ""
        ),
        "createdAt": row.get("created_at", ""),
    }


# =========================================================
# HTTP SERVER
# =========================================================

class AppHandler(SimpleHTTPRequestHandler):

    def __init__(self, *args, **kwargs):
        super().__init__(
            *args,
            directory=str(BASE_DIR / "public"),
            **kwargs
        )

    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")

        self.send_response(status)

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )

        self.send_header(
            "Content-Length",
            str(len(body))
        )

        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        try:
            length = int(
                self.headers.get("Content-Length", "0") or 0
            )
        except ValueError:
            return {}

        if length <= 0 or length > 65_536:
            return {}

        raw = self.rfile.read(length)

        try:
            result = json.loads(raw.decode("utf-8"))
            return result if isinstance(result, dict) else {}
        except Exception:
            return {}

    def require_admin(self) -> bool:
        auth = self.headers.get("Authorization", "")

        token = (
            auth[7:].strip()
            if auth.startswith("Bearer ")
            else ""
        )

        expiry = SESSION_TOKENS.get(token)

        if not expiry or time.time() > expiry:
            SESSION_TOKENS.pop(token, None)

            self.send_json(
                401,
                {"error": "Session expired. Please sign in again."}
            )

            return False

        return True

    # =====================================================
    # GET
    # =====================================================

    def do_GET(self) -> None:
        path = self.path.split("?")[0]

        if path == "/api/admin/bookings":

            if not self.require_admin():
                return

            cfg = get_config()

            if cfg["supabase_enabled"]:

                ok, result = supabase_request(
                    cfg,
                    "GET",
                    "bookings?select=*&order=created_at.desc&limit=200"
                )

                if not ok:
                    self.send_json(502, {"error": result})
                    return

                self.send_json(
                    200,
                    {
                        "bookings": [
                            db_to_booking(r) for r in result
                        ],
                        "storage": "supabase"
                    }
                )

            else:
                self.send_json(
                    200,
                    {
                        "bookings": local_read("bookings.json"),
                        "storage": "local"
                    }
                )

            return

        if path == "/api/admin/enquiries":

            if not self.require_admin():
                return

            cfg = get_config()

            if cfg["supabase_enabled"]:

                ok, result = supabase_request(
                    cfg,
                    "GET",
                    "enquiries?select=*&order=created_at.desc&limit=200"
                )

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

                self.send_json(
                    200,
                    {
                        "enquiries": rows,
                        "storage": "supabase"
                    }
                )

            else:
                self.send_json(
                    200,
                    {
                        "enquiries": local_read("enquiries.json"),
                        "storage": "local"
                    }
                )

            return

        super().do_GET()

    # =====================================================
    # POST ROUTES
    # =====================================================

    def do_POST(self) -> None:
        path = self.path.split("?")[0]

        if path == "/api/admin/login":
            self.handle_password_login()
            return

        if path == "/api/admin/forgot-password":
            self.handle_forgot_password()
            return

        if path == "/api/admin/reset-password":
            self.handle_reset_password()
            return

        if path == "/api/admin/change-password":
            self.handle_change_password()
            return

        if path == "/api/bookings":
            self.handle_create_booking()
            return

        if path == "/api/enquiries":
            self.handle_create_enquiry()
            return

        self.send_json(
            404,
            {"error": "Endpoint not found"}
        )

    # =====================================================
    # PATCH
    # =====================================================

    def do_PATCH(self) -> None:
        path = self.path.split("?")[0]

        if path.startswith("/api/admin/bookings/"):

            if not self.require_admin():
                return

            ref_id = urllib.parse.unquote(
                path.removeprefix("/api/admin/bookings/")
            ).strip()

            body = self.read_json()

            status = str(
                body.get("status", "")
            ).strip()

            if status not in (
                "Pending",
                "Confirmed",
                "Completed",
                "Cancelled"
            ):
                self.send_json(
                    400,
                    {"error": "Invalid booking status."}
                )
                return

            cfg = get_config()

            if cfg["supabase_enabled"]:

                encoded = urllib.parse.quote(
                    ref_id, safe=""
                )

                ok, result = supabase_request(
                    cfg,
                    "PATCH",
                    f"bookings?ref_id=eq.{encoded}",
                    {"status": status}
                )

                if not ok:
                    self.send_json(502, {"error": result})
                    return

                self.send_json(
                    200,
                    {"ok": True, "storage": "supabase"}
                )

            else:

                rows = [
                    {**r, "status": status}
                    if r.get("refId") == ref_id else r
                    for r in local_read("bookings.json")
                ]

                local_write("bookings.json", rows)

                self.send_json(
                    200,
                    {"ok": True, "storage": "local"}
                )

            return

        self.send_json(
            404,
            {"error": "Endpoint not found"}
        )

    # =====================================================
    # DELETE
    # =====================================================

    def do_DELETE(self) -> None:
        path = self.path.split("?")[0]

        if path.startswith("/api/admin/bookings/"):

            if not self.require_admin():
                return

            ref_id = urllib.parse.unquote(
                path.removeprefix("/api/admin/bookings/")
            ).strip()

            cfg = get_config()

            if cfg["supabase_enabled"]:

                encoded = urllib.parse.quote(
                    ref_id, safe=""
                )

                ok, result = supabase_request(
                    cfg,
                    "DELETE",
                    f"bookings?ref_id=eq.{encoded}"
                )

                if not ok:
                    self.send_json(502, {"error": result})
                    return

                self.send_json(
                    200,
                    {"ok": True, "storage": "supabase"}
                )

            else:

                rows = [
                    r for r in local_read("bookings.json")
                    if r.get("refId") != ref_id
                ]

                local_write("bookings.json", rows)

                self.send_json(
                    200,
                    {"ok": True, "storage": "local"}
                )

            return

        if path.startswith("/api/admin/enquiries/"):

            if not self.require_admin():
                return

            enq_id = urllib.parse.unquote(
                path.removeprefix("/api/admin/enquiries/")
            ).strip()

            cfg = get_config()

            if cfg["supabase_enabled"]:

                encoded = urllib.parse.quote(
                    enq_id, safe=""
                )

                ok, result = supabase_request(
                    cfg,
                    "DELETE",
                    f"enquiries?id=eq.{encoded}"
                )

                if not ok:
                    self.send_json(502, {"error": result})
                    return

                self.send_json(
                    200,
                    {"ok": True, "storage": "supabase"}
                )

            else:

                rows = [
                    r for r in local_read("enquiries.json")
                    if r.get("id") != enq_id
                ]

                local_write("enquiries.json", rows)

                self.send_json(
                    200,
                    {"ok": True, "storage": "local"}
                )

            return

        self.send_json(
            404,
            {"error": "Endpoint not found"}
        )

    # =====================================================
    # PASSWORD LOGIN
    # =====================================================

    def handle_password_login(self) -> None:
        body = self.read_json()

        email = str(
            body.get("email", "")
        ).strip().lower()

        password = str(
            body.get("password", "")
        )

        try:
            auth = load_admin_auth()

        except RuntimeError as exc:
            self.send_json(
                500,
                {"error": str(exc)}
            )
            return

        if (
            email != auth["email"]
            or not verify_password(password, auth["password"])
        ):
            self.send_json(
                401,
                {"error": "Incorrect email or password."}
            )
            return

        token = secrets.token_urlsafe(32)

        SESSION_TOKENS[token] = (
            time.time() + SESSION_TTL
        )

        self.send_json(
            200,
            {
                "ok": True,
                "token": token
            }
        )

    # =====================================================
    # FORGOT PASSWORD
    # =====================================================

    def handle_forgot_password(self) -> None:
        body = self.read_json()

        email = str(
            body.get("email", "")
        ).strip().lower()

        try:
            auth = load_admin_auth()

        except RuntimeError as exc:
            self.send_json(
                500,
                {"error": str(exc)}
            )
            return

        if email != auth["email"]:
            self.send_json(
                200,
                {
                    "ok": True,
                    "message": (
                        "If the address is registered, "
                        "a reset email will be sent."
                    )
                }
            )
            return

        cfg = get_config()

        if cfg["provider"] not in ("brevo", "resend"):
            self.send_json(
                503,
                {
                    "error": (
                        "Password reset email is not configured. "
                        "Configure Brevo or Resend."
                    )
                }
            )
            return

        token = secrets.token_urlsafe(32)

        token_hash = hashlib.sha256(
            token.encode()
        ).hexdigest()

        RESET_TOKENS.clear()

        RESET_TOKENS[token_hash] = {
            "email": email,
            "expires": time.time() + RESET_TTL
        }

        reset_base = os.environ.get(
            "ADMIN_RESET_URL",
            "http://localhost:8765/admin.html"
        ).strip().rstrip("?")

        reset_url = (
            reset_base
            + "?reset_token="
            + urllib.parse.quote(token, safe="")
        )

        ok, message = send_password_reset_email(
            cfg,
            email,
            reset_url
        )

        if not ok:
            RESET_TOKENS.pop(token_hash, None)

            self.send_json(
                502,
                {"error": message}
            )
            return

        self.send_json(
            200,
            {
                "ok": True,
                "message": (
                    "Password reset email sent. "
                    "Please check your inbox."
                )
            }
        )

    # =====================================================
    # RESET PASSWORD
    # =====================================================

    def handle_reset_password(self) -> None:
        body = self.read_json()

        token = str(
            body.get("token", "")
        ).strip()

        password = str(
            body.get("password", "")
        )

        if (
            len(password) < 12
            or len(password) > MAX_PASSWORD_LENGTH
        ):
            self.send_json(
                400,
                {
                    "error": (
                        "Password must be between "
                        "12 and 128 characters."
                    )
                }
            )
            return

        token_hash = hashlib.sha256(
            token.encode()
        ).hexdigest()

        record = RESET_TOKENS.get(token_hash)

        if not record or time.time() > record["expires"]:
            RESET_TOKENS.pop(token_hash, None)

            self.send_json(
                400,
                {
                    "error": (
                        "Reset link is invalid or expired. "
                        "Request a new one."
                    )
                }
            )
            return

        try:
            auth = load_admin_auth()

            if record["email"] != auth["email"]:
                self.send_json(
                    400,
                    {"error": "Invalid reset link."}
                )
                return

            auth["password"] = hash_password(password)

            save_admin_auth(auth)

        except (RuntimeError, OSError) as exc:
            self.send_json(
                500,
                {"error": str(exc)}
            )
            return

        RESET_TOKENS.pop(token_hash, None)
        SESSION_TOKENS.clear()

        self.send_json(
            200,
            {
                "ok": True,
                "message": (
                    "Password changed successfully. "
                    "Please sign in."
                )
            }
        )

    # =====================================================
    # CHANGE PASSWORD
    # =====================================================

    def handle_change_password(self) -> None:
        if not self.require_admin():
            return

        body = self.read_json()

        current_password = str(
            body.get("currentPassword", "")
        )

        new_password = str(
            body.get("newPassword", "")
        )

        if (
            len(new_password) < 12
            or len(new_password) > MAX_PASSWORD_LENGTH
        ):
            self.send_json(
                400,
                {
                    "error": (
                        "New password must be between "
                        "12 and 128 characters."
                    )
                }
            )
            return

        try:
            auth = load_admin_auth()

            if not verify_password(
                current_password,
                auth["password"]
            ):
                self.send_json(
                    401,
                    {"error": "Current password is incorrect."}
                )
                return

            auth["password"] = hash_password(
                new_password
            )

            save_admin_auth(auth)

        except (RuntimeError, OSError) as exc:
            self.send_json(
                500,
                {"error": str(exc)}
            )
            return

        SESSION_TOKENS.clear()

        self.send_json(
            200,
            {
                "ok": True,
                "message": (
                    "Password changed. Please sign in again."
                )
            }
        )

    # =====================================================
    # CREATE BOOKING
    # =====================================================

    def handle_create_booking(self) -> None:
        body = self.read_json()

        required = (
            "customer_name",
            "phone",
            "trip_type",
            "pickup",
            "drop",
            "travel_date",
            "pickup_time",
            "vehicle"
        )

        if any(
            not str(body.get(k, "")).strip()
            for k in required
        ):
            self.send_json(
                400,
                {"error": "Missing required booking fields."}
            )
            return

        ref_id = str(
            body.get("refId")
            or f"MTC-{time.strftime('%Y')}-{secrets.randbelow(9000) + 1000}"
        ).strip()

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
            "additional_requirements": str(
                body.get("additional_requirements", "")
            ).strip(),
            "special_instructions": str(
                body.get("special_instructions", "")
            ).strip(),
            "createdAt": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ",
                time.gmtime()
            ),
        }

        cfg = get_config()

        if cfg["supabase_enabled"]:

            ok, result = supabase_request(
                cfg,
                "POST",
                "bookings",
                booking_to_db(record)
            )

            if not ok:
                self.send_json(
                    502,
                    {"error": result}
                )
                return

            self.send_json(
                201,
                {
                    "ok": True,
                    "refId": ref_id,
                    "storage": "supabase"
                }
            )
            return

        rows = local_read("bookings.json")

        rows.insert(0, record)

        local_write(
            "bookings.json",
            rows[:200]
        )

        self.send_json(
            201,
            {
                "ok": True,
                "refId": ref_id,
                "storage": "local"
            }
        )

    # =====================================================
    # CREATE ENQUIRY
    # =====================================================

    def handle_create_enquiry(self) -> None:
        body = self.read_json()

        name = str(
            body.get("name", "")
        ).strip()

        contact = str(
            body.get("contact", "")
        ).strip()

        message = str(
            body.get("message", "")
        ).strip()

        if not (name and contact and message):
            self.send_json(
                400,
                {
                    "error": (
                        "Name, contact, and message are required."
                    )
                }
            )
            return

        enq_id = str(
            body.get("id")
            or f"ENQ-{secrets.randbelow(9000) + 1000}"
        ).strip()

        record = {
            "id": enq_id,
            "name": name,
            "contact": contact,
            "message": message,
            "createdAt": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ",
                time.gmtime()
            ),
        }

        cfg = get_config()

        if cfg["supabase_enabled"]:

            ok, result = supabase_request(
                cfg,
                "POST",
                "enquiries",
                {
                    "id": enq_id,
                    "name": name,
                    "contact": contact,
                    "message": message
                }
            )

            if not ok:
                self.send_json(
                    502,
                    {"error": result}
                )
                return

            self.send_json(
                201,
                {
                    "ok": True,
                    "id": enq_id,
                    "storage": "supabase"
                }
            )
            return

        rows = local_read("enquiries.json")

        rows.insert(0, record)

        local_write(
            "enquiries.json",
            rows[:200]
        )

        self.send_json(
            201,
            {
                "ok": True,
                "id": enq_id,
                "storage": "local"
            }
        )


# =========================================================
# START SERVER
# =========================================================

if __name__ == "__main__":

    host = os.environ.get(
        "HOST",
        "0.0.0.0"
    )

    port = int(
        os.environ.get("PORT", "8765")
    )

    server = ThreadingHTTPServer(
        (host, port),
        AppHandler
    )

    print(
        f"Mangalore Taxi Corporation server running "
        f"at http://{host}:{port}"
    )

    server.serve_forever()
