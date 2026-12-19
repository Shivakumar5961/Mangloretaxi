const SESSION_TTL_SECONDS = 28800; // 8 hours
const MAX_BODY_BYTES = 65_536;
const VALID_BOOKING_STATUSES = new Set([
  "Pending",
  "Confirmed",
  "Completed",
  "Cancelled",
]);

interface WorkerEnv extends Env {
  ADMIN_PASSWORD?: string;
  SESSION_SECRET?: string;
  SUPABASE_URL?: string;
  SUPABASE_SERVICE_ROLE_KEY?: string;
}

interface SessionPayload {
  sub: string;
  iat: number;
  exp: number;
}

interface BookingDbRow {
  ref_id?: string;
  status?: string;
  customer_name?: string;
  phone?: string;
  email?: string;
  trip_type?: string;
  pickup?: string;
  drop_location?: string;
  travel_date?: string;
  pickup_time?: string;
  vehicle?: string;
  passengers?: string;
  luggage?: string;
  rental_duration?: string;
  additional_requirements?: string;
  special_instructions?: string;
  created_at?: string;
}

interface EnquiryDbRow {
  id?: string;
  name?: string;
  contact?: string;
  message?: string;
  created_at?: string;
}

function jsonResponse(data: Record<string, unknown>, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

async function readJsonBody(request: Request): Promise<Record<string, unknown>> {
  const contentLength = Number(request.headers.get("Content-Length") || "0");
  if (Number.isFinite(contentLength) && contentLength > MAX_BODY_BYTES) {
    return {};
  }

  try {
    const raw = await request.text();
    if (!raw || raw.length > MAX_BODY_BYTES) {
      return {};
    }
    const parsed: unknown = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return {};
  } catch {
    return {};
  }
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(input: string): Uint8Array | null {
  try {
    const base64 = input.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const binary = atob(padded);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    return bytes;
  } catch {
    return null;
  }
}

async function timingSafeStringEqual(a: string, b: string): Promise<boolean> {
  const encoder = new TextEncoder();
  const [digestA, digestB] = await Promise.all([
    crypto.subtle.digest("SHA-256", encoder.encode(a)),
    crypto.subtle.digest("SHA-256", encoder.encode(b)),
  ]);
  return crypto.subtle.timingSafeEqual(digestA, digestB);
}

async function importHmacKey(secret: string): Promise<CryptoKey> {
  return crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
}

function getSigningSecret(env: WorkerEnv): string {
  return (env.SESSION_SECRET || env.ADMIN_PASSWORD || "").trim();
}

async function signSessionToken(email: string, secret: string): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  const payload: SessionPayload = {
    sub: email,
    iat: now,
    exp: now + SESSION_TTL_SECONDS,
  };
  const encodedPayload = toBase64Url(
    new TextEncoder().encode(JSON.stringify(payload)),
  );
  const key = await importHmacKey(secret);
  const sigBuffer = await crypto.subtle.sign(
    "HMAC",
    key,
    new TextEncoder().encode(encodedPayload),
  );
  const encodedSig = toBase64Url(new Uint8Array(sigBuffer));
  return `${encodedPayload}.${encodedSig}`;
}

async function verifySessionToken(
  token: string,
  secret: string,
): Promise<SessionPayload | null> {
  if (!token || !secret) return null;

  const parts = token.split(".");
  if (parts.length !== 2) return null;

  const [encodedPayload, encodedSig] = parts;
  const sigBytes = fromBase64Url(encodedSig);
  const payloadBytes = fromBase64Url(encodedPayload);
  if (!sigBytes || !payloadBytes) return null;

  const key = await importHmacKey(secret);
  const valid = await crypto.subtle.verify(
    "HMAC",
    key,
    sigBytes,
    new TextEncoder().encode(encodedPayload),
  );
  if (!valid) return null;

  try {
    const payload = JSON.parse(
      new TextDecoder().decode(payloadBytes),
    ) as SessionPayload;
    const now = Math.floor(Date.now() / 1000);
    if (typeof payload.exp !== "number" || now > payload.exp) {
      return null;
    }
    return payload;
  } catch {
    return null;
  }
}

async function requireAdmin(
  request: Request,
  env: WorkerEnv,
): Promise<Response | null> {
  const authHeader = request.headers.get("Authorization") || "";
  const token = authHeader.startsWith("Bearer ")
    ? authHeader.slice(7).trim()
    : "";
  const secret = getSigningSecret(env);

  const session = await verifySessionToken(token, secret);
  if (!session) {
    return jsonResponse(
      { error: "Session expired. Please sign in again." },
      401,
    );
  }
  return null;
}

function randomFourDigits(): number {
  const buf = new Uint32Array(1);
  crypto.getRandomValues(buf);
  return 1000 + (buf[0] % 9000);
}

function getSupabaseConfig(env: WorkerEnv): {
  url: string;
  key: string;
} | null {
  const url = (env.SUPABASE_URL || "").trim().replace(/\/+$/, "");
  const key = (env.SUPABASE_SERVICE_ROLE_KEY || "").trim();
  if (!url || !key) return null;
  return { url, key };
}

async function supabaseRequest<T>(
  env: WorkerEnv,
  method: string,
  endpoint: string,
  payload?: Record<string, unknown>,
): Promise<{ ok: true; data: T } | { ok: false; status: number; error: string }> {
  const cfg = getSupabaseConfig(env);
  if (!cfg) {
    return {
      ok: false,
      status: 503,
      error:
        "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY secrets.",
    };
  }

  try {
    const res = await fetch(`${cfg.url}/rest/v1/${endpoint}`, {
      method,
      headers: {
        apikey: cfg.key,
        Authorization: `Bearer ${cfg.key}`,
        "Content-Type": "application/json",
        Prefer: "return=representation",
      },
      body: payload !== undefined ? JSON.stringify(payload) : undefined,
    });

    const raw = (await res.text()).trim();
    if (!res.ok) {
      return {
        ok: false,
        status: 502,
        error: `Supabase error (${res.status}): ${raw.slice(0, 240)}`,
      };
    }

    const data = (raw ? JSON.parse(raw) : []) as T;
    return { ok: true, data };
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return {
      ok: false,
      status: 502,
      error: `Supabase request failed: ${msg}`,
    };
  }
}

function dbToBooking(row: BookingDbRow): Record<string, string> {
  return {
    refId: row.ref_id || "",
    status: row.status || "Pending",
    customer_name: row.customer_name || "",
    phone: row.phone || "",
    email: row.email || "",
    trip_type: row.trip_type || "",
    pickup: row.pickup || "",
    drop: row.drop_location || "",
    travel_date: row.travel_date || "",
    pickup_time: row.pickup_time || "",
    vehicle: row.vehicle || "",
    passengers: row.passengers || "1",
    luggage: row.luggage || "",
    rental_duration: row.rental_duration || "",
    additional_requirements: row.additional_requirements || "",
    special_instructions: row.special_instructions || "",
    createdAt: row.created_at || "",
  };
}

function strField(body: Record<string, unknown>, key: string, fallback = ""): string {
  const val = body[key];
  if (val === undefined || val === null) return fallback;
  return String(val).trim();
}

async function handleAdminLogin(
  request: Request,
  env: WorkerEnv,
): Promise<Response> {
  const configuredPassword = env.ADMIN_PASSWORD || "";
  if (!configuredPassword) {
    return jsonResponse(
      {
        error:
          "Admin login is not configured. Set ADMIN_PASSWORD in Cloudflare Worker secrets.",
      },
      500,
    );
  }

  const configuredEmail = (
    env.ADMIN_EMAIL || "mangloretaxicorporation23@gmail.com"
  )
    .trim()
    .toLowerCase();

  const body = await readJsonBody(request);
  const email = strField(body, "email").toLowerCase();
  const password =
    body.password === undefined || body.password === null
      ? ""
      : String(body.password);

  const [emailOk, passwordOk] = await Promise.all([
    timingSafeStringEqual(email, configuredEmail),
    timingSafeStringEqual(password, configuredPassword),
  ]);

  if (!emailOk || !passwordOk) {
    return jsonResponse({ error: "Incorrect email or password." }, 401);
  }

  const token = await signSessionToken(configuredEmail, getSigningSecret(env));
  return jsonResponse({ ok: true, token }, 200);
}

async function handleCreateBooking(
  request: Request,
  env: WorkerEnv,
): Promise<Response> {
  const body = await readJsonBody(request);

  const required = [
    "customer_name",
    "phone",
    "trip_type",
    "pickup",
    "drop",
    "travel_date",
    "pickup_time",
    "vehicle",
  ];

  if (required.some((k) => !strField(body, k))) {
    return jsonResponse({ error: "Missing required booking fields." }, 400);
  }

  const refId =
    strField(body, "refId") ||
    `MTC-${new Date().getUTCFullYear()}-${randomFourDigits()}`;

  const dbPayload = {
    ref_id: refId,
    status: strField(body, "status", "Pending") || "Pending",
    customer_name: strField(body, "customer_name"),
    phone: strField(body, "phone"),
    email: strField(body, "email"),
    trip_type: strField(body, "trip_type"),
    pickup: strField(body, "pickup"),
    drop_location: strField(body, "drop"),
    travel_date: strField(body, "travel_date"),
    pickup_time: strField(body, "pickup_time"),
    vehicle: strField(body, "vehicle"),
    passengers: strField(body, "passengers", "1") || "1",
    luggage: strField(body, "luggage"),
    rental_duration: strField(body, "rental_duration"),
    additional_requirements: strField(body, "additional_requirements"),
    special_instructions: strField(body, "special_instructions"),
  };

  const result = await supabaseRequest<BookingDbRow[]>(
    env,
    "POST",
    "bookings",
    dbPayload,
  );
  if (!result.ok) {
    return jsonResponse({ error: result.error }, result.status);
  }

  return jsonResponse({ ok: true, refId, storage: "supabase" }, 201);
}

async function handleCreateEnquiry(
  request: Request,
  env: WorkerEnv,
): Promise<Response> {
  const body = await readJsonBody(request);
  const name = strField(body, "name");
  const contact = strField(body, "contact");
  const message = strField(body, "message");

  if (!name || !contact || !message) {
    return jsonResponse(
      { error: "Name, contact, and message are required." },
      400,
    );
  }

  const id = strField(body, "id") || `ENQ-${randomFourDigits()}`;

  const result = await supabaseRequest<EnquiryDbRow[]>(
    env,
    "POST",
    "enquiries",
    { id, name, contact, message },
  );
  if (!result.ok) {
    return jsonResponse({ error: result.error }, result.status);
  }

  return jsonResponse({ ok: true, id, storage: "supabase" }, 201);
}

async function handleApiRequest(
  request: Request,
  env: WorkerEnv,
  pathname: string,
): Promise<Response> {
  const method = request.method.toUpperCase();

  // Public routes
  if (method === "POST" && pathname === "/api/admin/login") {
    return handleAdminLogin(request, env);
  }
  if (method === "POST" && pathname === "/api/bookings") {
    return handleCreateBooking(request, env);
  }
  if (method === "POST" && pathname === "/api/enquiries") {
    return handleCreateEnquiry(request, env);
  }

  // Protected admin routes
  if (method === "GET" && pathname === "/api/admin/bookings") {
    const authErr = await requireAdmin(request, env);
    if (authErr) return authErr;

    const result = await supabaseRequest<BookingDbRow[]>(
      env,
      "GET",
      "bookings?select=*&order=created_at.desc&limit=200",
    );
    if (!result.ok) {
      return jsonResponse({ error: result.error }, result.status);
    }
    return jsonResponse({
      bookings: result.data.map(dbToBooking),
      storage: "supabase",
    });
  }

  if (method === "GET" && pathname === "/api/admin/enquiries") {
    const authErr = await requireAdmin(request, env);
    if (authErr) return authErr;

    const result = await supabaseRequest<EnquiryDbRow[]>(
      env,
      "GET",
      "enquiries?select=*&order=created_at.desc&limit=200",
    );
    if (!result.ok) {
      return jsonResponse({ error: result.error }, result.status);
    }
    const enquiries = result.data.map((r) => ({
      id: r.id || "",
      name: r.name || "",
      contact: r.contact || "",
      message: r.message || "",
      createdAt: r.created_at || "",
    }));
    return jsonResponse({ enquiries, storage: "supabase" });
  }

  if (pathname.startsWith("/api/admin/bookings/")) {
    const authErr = await requireAdmin(request, env);
    if (authErr) return authErr;

    const refId = decodeURIComponent(
      pathname.slice("/api/admin/bookings/".length),
    ).trim();
    if (!refId) {
      return jsonResponse({ error: "Missing booking reference ID." }, 400);
    }

    if (method === "PATCH") {
      const body = await readJsonBody(request);
      const status = strField(body, "status");
      if (!VALID_BOOKING_STATUSES.has(status)) {
        return jsonResponse({ error: "Invalid booking status." }, 400);
      }
      const result = await supabaseRequest<BookingDbRow[]>(
        env,
        "PATCH",
        `bookings?ref_id=eq.${encodeURIComponent(refId)}`,
        { status },
      );
      if (!result.ok) {
        return jsonResponse({ error: result.error }, result.status);
      }
      return jsonResponse({ ok: true, storage: "supabase" });
    }

    if (method === "DELETE") {
      const result = await supabaseRequest<BookingDbRow[]>(
        env,
        "DELETE",
        `bookings?ref_id=eq.${encodeURIComponent(refId)}`,
      );
      if (!result.ok) {
        return jsonResponse({ error: result.error }, result.status);
      }
      return jsonResponse({ ok: true, storage: "supabase" });
    }
  }

  if (method === "DELETE" && pathname.startsWith("/api/admin/enquiries/")) {
    const authErr = await requireAdmin(request, env);
    if (authErr) return authErr;

    const enqId = decodeURIComponent(
      pathname.slice("/api/admin/enquiries/".length),
    ).trim();
    if (!enqId) {
      return jsonResponse({ error: "Missing enquiry ID." }, 400);
    }

    const result = await supabaseRequest<EnquiryDbRow[]>(
      env,
      "DELETE",
      `enquiries?id=eq.${encodeURIComponent(enqId)}`,
    );
    if (!result.ok) {
      return jsonResponse({ error: result.error }, result.status);
    }
    return jsonResponse({ ok: true, storage: "supabase" });
  }

  return jsonResponse({ error: "Endpoint not found" }, 404);
}

export default {
  async fetch(request: Request, env: WorkerEnv): Promise<Response> {
    try {
      const url = new URL(request.url);

      if (url.pathname.startsWith("/api/")) {
        return await handleApiRequest(request, env, url.pathname);
      }

      return await env.ASSETS.fetch(request);
    } catch (err) {
      console.error("Unhandled worker error:", err);
      return jsonResponse({ error: "Internal server error." }, 500);
    }
  },
} satisfies ExportedHandler<WorkerEnv>;
