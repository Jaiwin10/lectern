"""Google sign-in. Optional: without GOOGLE_CLIENT_ID, Lectern works on one computer with no accounts.

It is the standard OpenID Connect code flow with PKCE, done on the server, so no Google key or token
ever reaches the page. Lectern keeps the name, email and picture that Google returns, and nothing else
from Google. The browser holds one random session cookie; the database holds only its hash.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import logging
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import sqlalchemy as sa
from anyio import to_thread
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from . import db
from .config import settings
from .schema import ai_answers, classes, courses, documents, jobs, lessons, quizzes, sessions, users
from .scope import acting_for

log = logging.getLogger("lectern.accounts")
router = APIRouter(prefix="/api/auth")

GOOGLE_PAGE = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
LASTS = 30 * 86_400
FLOW_LASTS = 600
FLOW = "lectern_signin"
OWNED = (lessons, classes, courses, documents, jobs)


def enabled() -> bool:
    return bool(settings.google_client_id)


def _home() -> Any:
    return urlsplit(settings.public_url)


def _secure() -> bool:
    return _home().scheme == "https"


def cookie_name() -> str:
    """The __Host- prefix makes browsers refuse the cookie from any other site or without https."""
    return "__Host-lectern" if _secure() else "lectern_session"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------- who may sign in

def _local() -> bool:
    return _home().hostname in ("localhost", "127.0.0.1", "::1")


def _private() -> bool:
    """This computer or the school's own network, such as 192.168.1.20, which the internet can't reach."""
    try:
        return _local() or ipaddress.ip_address(_home().hostname or "").is_private
    except ValueError:
        return False


def allowed(email: str) -> bool:
    """On a public address the owner must say who may use their AI allowance. On their own computer anyone may."""
    rules = [r.strip().lower() for r in settings.allowed_emails.split(",") if r.strip()]
    if not rules:
        return _local()
    email = email.lower()
    return any(r == "*" or r == email or (r.startswith("@") and email.endswith(r)) for r in rules)


# ---------------------------------------------------------------- people and sessions

def sign_in(google_id: str, email: str, name: str, picture: str) -> str:
    """Create or update the person and return a new session token."""
    token, now = secrets.token_urlsafe(32), time.time()
    fields = {"email": email[:320], "name": (name or email)[:200], "picture": picture if picture.startswith("https://") else ""}
    with db.write() as conn:
        found = db.one(conn, sa.select(users.c.id).where(users.c.google_id == google_id))
        user_id = found["id"] if found else db.new_id()
        if found:
            conn.execute(users.update().where(users.c.id == user_id).values(**db.clean(fields)))
        else:
            conn.execute(users.insert().values(id=user_id, google_id=google_id, created_at=now, **db.clean(fields)))
        # Work from before accounts existed goes to the only person here. With several people it stays
        # hidden, because there is no way to know whose it is.
        if conn.execute(sa.select(sa.func.count()).select_from(users)).scalar_one() == 1:
            for table in OWNED:
                conn.execute(table.update().where(table.c.owner_id.is_(None)).values(owner_id=user_id))
        conn.execute(sessions.delete().where(sessions.c.expires_at < now))
        conn.execute(sessions.insert().values(token_hash=_hash(token), user_id=user_id, expires_at=now + LASTS))
    return token


def person(token: str | None) -> dict[str, Any] | None:
    if not token or len(token) > 200:
        return None
    with db.read() as conn:
        return db.one(conn, sa.select(users.c.id, users.c.email, users.c.name, users.c.picture)
                      .join(sessions, sessions.c.user_id == users.c.id)
                      .where(sessions.c.token_hash == _hash(token), sessions.c.expires_at > time.time()))


def sign_out(token: str | None) -> None:
    if token:
        with db.write() as conn:
            conn.execute(sessions.delete().where(sessions.c.token_hash == _hash(token)))


def delete_account(user_id: str) -> None:
    """Everything this person made, for good. Quizzes, answers, versions and files go with their lessons."""
    with db.write() as conn:
        for table in OWNED:
            conn.execute(table.delete().where(table.c.owner_id == user_id))
        conn.execute(users.delete().where(users.c.id == user_id))
        # Remembered AI answers quote lessons and don't say whose they were. Asking again costs little.
        conn.execute(ai_answers.delete())


# ---------------------------------------------------------------- the gate in front of every request

OPEN = re.compile(r"/api/(?:health|auth/.*)$")
_NAMED = re.compile(r"/api/(lessons|quizzes|classes|courses|documents|jobs)/([^/]+)")


def _owns(user_id: str, kind: str, row_id: str) -> bool:
    if kind == "quizzes":
        query = sa.select(quizzes.c.id).join(lessons, lessons.c.id == quizzes.c.lesson_id).where(quizzes.c.id == row_id, lessons.c.owner_id == user_id)
    else:
        table = {"lessons": lessons, "classes": classes, "courses": courses, "documents": documents, "jobs": jobs}[kind]
        query = sa.select(table.c.id).where(table.c.id == row_id, table.c.owner_id == user_id)
    with db.read() as conn:
        return conn.execute(query).first() is not None


def _same_site(request: Request) -> bool:
    """Refuse changes sent by another website. The cookie's SameSite rule already stops most of them."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return False
    origin = request.headers.get("origin")
    return origin is None or urlsplit(origin).netloc in (_home().netloc, request.headers.get("host"))


class Gate:
    """Signs each API request in, and checks that whatever its address names belongs to that person.

    The queries themselves are limited to the person as well (see scope.py), so a mistake in one of the
    two is still caught by the other.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith("/api/") or OPEN.fullmatch(path):
            return await self.app(scope, receive, send)
        if not enabled():
            if _private():
                return await self.app(scope, receive, send)
            # One forgotten setting must not hand every lesson, and the AI allowance, to the whole internet.
            closed = "Lectern is on a public address, so it stays closed until GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are set."
            return await JSONResponse({"detail": closed}, 503)(scope, receive, send)
        request = Request(scope)
        user = await to_thread.run_sync(person, request.cookies.get(cookie_name()))
        problem = None
        if user is None:
            problem = JSONResponse({"detail": "Sign in to continue."}, 401)
        elif not _same_site(request):
            problem = JSONResponse({"detail": "This request came from another website."}, 403)
        else:
            named = _NAMED.match(path)
            if named and not await to_thread.run_sync(_owns, user["id"], *named.groups()):
                problem = JSONResponse({"detail": "Not found."}, 404)
        if problem is not None:
            return await problem(scope, receive, send)
        with acting_for(user["id"]):
            await self.app(scope, receive, send)


# ---------------------------------------------------------------- routes

def _set(response: Response, name: str, value: str, seconds: int, path: str = "/") -> None:
    response.set_cookie(name, value, max_age=seconds, httponly=True, secure=_secure(), samesite="lax", path=path)


def _redirect_uri() -> str:
    return f"{settings.public_url}/api/auth/callback"


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    if not enabled():
        return {"enabled": False, "user": None}
    user = person(request.cookies.get(cookie_name()))
    return {"enabled": True, "user": user and {k: user[k] for k in ("email", "name", "picture")}}


@router.get("/google")
def to_google(request: Request, next: str = "/") -> Response:
    if not enabled():
        raise HTTPException(404, "Sign-in isn't set up.")
    if request.headers.get("host") != _home().netloc:
        # Cookies belong to one address, and Google always returns to this one.
        return RedirectResponse(f"{settings.public_url}/api/auth/google?{urlencode({'next': next})}", 303)
    flow = {"state": secrets.token_urlsafe(24), "nonce": secrets.token_urlsafe(24), "verifier": secrets.token_urlsafe(48), "next": next if re.fullmatch(r"/(?![/\\])[\w\-./?=&%]*", next) else "/"}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(flow["verifier"].encode()).digest()).rstrip(b"=").decode()
    page = GOOGLE_PAGE + "?" + urlencode({
        "client_id": settings.google_client_id, "redirect_uri": _redirect_uri(), "response_type": "code", "scope": "openid email profile",
        "state": flow["state"], "nonce": flow["nonce"], "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account",
    })
    response = RedirectResponse(page, 303)
    _set(response, FLOW, base64.urlsafe_b64encode(json.dumps(flow).encode()).decode(), FLOW_LASTS, "/api/auth")
    return response


def _claims(id_token: str, nonce: str) -> dict[str, Any]:
    """Read and check who Google says this is.

    The token came straight from Google over TLS in answer to our own request, for which OpenID Connect
    allows the server's certificate to stand in for the token's signature (Core 1.0, 3.1.3.7).
    """
    body = id_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    if claims.get("iss") not in ISSUERS or claims.get("aud") != settings.google_client_id:
        raise ValueError("token is for someone else")
    if float(claims.get("exp", 0)) < time.time() or not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise ValueError("token is old or belongs to another sign-in")
    if not claims.get("sub") or not claims.get("email") or claims.get("email_verified") is not True:
        raise ValueError("no verified email")
    return claims


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = "") -> Response:
    def back(why: str) -> Response:
        response = RedirectResponse(f"/?signin={why}", 303)
        response.delete_cookie(FLOW, path="/api/auth")
        return response

    if not enabled():
        raise HTTPException(404, "Sign-in isn't set up.")
    if error:
        return back("cancelled")
    try:
        flow = json.loads(base64.urlsafe_b64decode(request.cookies.get(FLOW, "")))
        if not code or not secrets.compare_digest(state, flow["state"]):
            return back("again")
    except (ValueError, KeyError, TypeError):
        return back("again")
    try:
        reply = httpx.post(GOOGLE_TOKEN, timeout=15, data={
            "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
            "redirect_uri": _redirect_uri(), "grant_type": "authorization_code", "code_verifier": flow["verifier"],
        })
        reply.raise_for_status()
        claims = _claims(reply.json()["id_token"], flow["nonce"])
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        log.warning("Google sign-in failed: %s", type(exc).__name__)  # never the code, token or email
        return back("failed")
    if not allowed(claims["email"]):
        return back("notallowed")
    sign_out(request.cookies.get(cookie_name()))
    token = sign_in(claims["sub"], claims["email"], str(claims.get("name") or ""), str(claims.get("picture") or ""))
    response = RedirectResponse(flow["next"], 303)
    response.delete_cookie(FLOW, path="/api/auth")
    _set(response, cookie_name(), token, LASTS)
    return response


@router.post("/signout", status_code=204)
def leave(request: Request) -> Response:
    if not _same_site(request):
        raise HTTPException(403, "This request came from another website.")
    sign_out(request.cookies.get(cookie_name()))
    response = Response(status_code=204)
    response.delete_cookie(cookie_name(), path="/", secure=_secure(), httponly=True, samesite="lax")
    return response


class Goodbye(BaseModel):
    email: str


@router.delete("/account", status_code=204)
def remove_account(body: Goodbye, request: Request) -> Response:
    """The email is typed again, so this can't happen by a slip."""
    user = person(request.cookies.get(cookie_name())) if enabled() and _same_site(request) else None
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    if body.email.strip().lower() != user["email"].lower():
        raise HTTPException(422, "Type the email of this account to delete it.")
    delete_account(user["id"])
    response = Response(status_code=204)
    response.delete_cookie(cookie_name(), path="/", secure=_secure(), httponly=True, samesite="lax")
    return response
