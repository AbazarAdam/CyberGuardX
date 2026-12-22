"""CyberGuardX web application: JSON API plus the static interface."""
import logging
import mimetypes
import re
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config, db, report
from .netguard import TargetError, parse_target
from .ratelimit import limiter
from .scanner import engine, jobs
from .tools import breach, mailheaders, passwords, phishing

log = logging.getLogger("cyberguardx")
# Some Windows registries map .js to text/plain, which browsers refuse to run as a module.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
MAX_REQUEST = 200_000
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

docs = config.docs_enabled()
app = FastAPI(title="CyberGuardX", version=config.VERSION,
              docs_url="/api/docs" if docs else None, redoc_url=None,
              openapi_url="/api/openapi.json" if docs else None)


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # Block other websites from driving this local app through the visitor's browser.
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return _error(403, "Cross-site requests are not allowed.")
        if request.method != "DELETE":
            if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return _error(415, "Send the request as application/json.")
            length = request.headers.get("content-length", "")
            if not length.isdigit():
                return _error(411, "Content-Length is required.")
            if int(length) > MAX_REQUEST:
                return _error(413, "The request is too large.")
    response = await call_next(request)
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    else:
        response.headers["Cache-Control"] = "no-cache"
    if docs and request.url.path == "/api/docs":
        del response.headers["Content-Security-Policy"]  # Swagger UI loads from a CDN
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts())


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.error("Unhandled error on %s", request.url.path, exc_info=exc)
    return _error(500, "Something went wrong. See the server log for details.")


from fastapi.exceptions import RequestValidationError  # noqa: E402


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    # The default handler echoes the input back, which could include a password.
    field = exc.errors()[0]["loc"][-1] if exc.errors() else "input"
    return _error(422, f"Check the value of '{field}'.")


def _limit(request: Request, bucket: str, limit: int, window: int) -> None:
    client = request.client.host if request.client else "unknown"
    wait = limiter.hit(bucket, client, limit, window)
    if wait:
        raise HTTPException(429, f"Too many requests. Try again in {wait} seconds.",
                            headers={"Retry-After": str(wait)})


class ScanIn(BaseModel):
    url: str = Field(min_length=3, max_length=2048)
    permission: bool = False


class UrlIn(BaseModel):
    url: str = Field(min_length=3, max_length=2048)


class EmailIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    consent: bool = False


class PasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    check_breaches: bool = True


class GenerateIn(BaseModel):
    mode: str = Field("random", pattern="^(random|passphrase)$")
    length: int = Field(20, ge=4, le=128)


class HeadersIn(BaseModel):
    headers: str = Field(min_length=10, max_length=100_000)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": config.VERSION}


@app.post("/api/scans", status_code=202)
def start_scan(body: ScanIn, request: Request):
    if not body.permission:
        raise HTTPException(403, "Confirm that you own this site or have permission to scan it.")
    try:
        parse_target(body.url)
    except TargetError as exc:
        raise HTTPException(400, str(exc)) from exc
    _limit(request, "scan", config.scan_limit(), 600)
    try:
        return {"job_id": jobs.start(body.url)}
    except jobs.Busy as exc:
        raise HTTPException(429, str(exc)) from exc


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown scan job.")
    return job


@app.delete("/api/jobs/{job_id}")
def cancel_job(job_id: str):
    if not jobs.cancel(job_id):
        raise HTTPException(409, "That scan is not running.")
    return {"status": "cancelled"}


def _website(scan_id: int) -> dict:
    scan = db.get(scan_id)
    if not scan or scan["kind"] != "website":
        raise HTTPException(404, "Scan not found.")
    return scan


@app.get("/api/scans/{scan_id}")
def scan_detail(scan_id: int):
    scan = _website(scan_id)
    older = db.previous("website", scan["target"], scan_id)
    scan["comparison"] = engine.compare(older["data"], scan["data"]) if older else None
    return scan


def _filename(scan: dict, ext: str) -> str:
    host = re.sub(r"[^a-z0-9.-]", "_", scan["data"]["host"])
    return f"cyberguardx-{host}-{scan['id']}.{ext}"


@app.get("/api/scans/{scan_id}/report")
def scan_report(scan_id: int, format: str = Query("html", pattern="^(html|json|csv)$")):
    scan = _website(scan_id)
    attach = {"Content-Disposition": f'attachment; filename="{_filename(scan, format)}"'}
    if format == "json":
        return JSONResponse(scan, headers=attach)
    if format == "csv":
        return Response(report.to_csv(scan["data"]["findings"]), media_type="text/csv", headers=attach)
    return HTMLResponse(report.render(scan), headers={
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"})


@app.post("/api/url")
def check_url(body: UrlIn, request: Request):
    _limit(request, "url", 120, 60)
    try:
        result = phishing.analyze(body.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.save("url", result["safe_url"], result["score"], result["verdict"], {})
    return result


@app.post("/api/email")
def check_email(body: EmailIn, request: Request):
    email = body.email.strip()
    if not re.fullmatch(r"[^@\s/\\]+@[^@\s/\\]+\.[^@\s/\\]{2,}", email):
        raise HTTPException(400, "Enter a valid email address.")
    if not body.consent:
        raise HTTPException(403, "Confirm that the address may be sent to the breach service.")
    _limit(request, "email", 10, 60)
    try:
        result = breach.check(email)
    except breach.LookupUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    db.save("email", result["email"], result["count"], result["risk"], {})
    return result


@app.post("/api/password")
def check_password(body: PasswordIn, request: Request):
    _limit(request, "password", 60, 60)
    return passwords.analyze(body.password, body.check_breaches)


@app.post("/api/password/generate")
def generate_password(body: GenerateIn):
    return passwords.generate(body.mode, body.length)


@app.post("/api/mail-headers")
def check_headers(body: HeadersIn, request: Request):
    _limit(request, "headers", 60, 60)
    try:
        return mailheaders.analyze(body.headers)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/history")
def history(kind: str = Query("", pattern="^(|website|url|email)$"), q: str = Query("", max_length=200)):
    return db.history(kind, q)


@app.delete("/api/history")
def clear_history():
    return {"deleted": db.delete()}


@app.delete("/api/history/{scan_id}")
def delete_history(scan_id: int):
    if not db.delete(scan_id):
        raise HTTPException(404, "Entry not found.")
    return {"deleted": 1}


@app.get("/api/stats")
def stats():
    return db.stats()


app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
