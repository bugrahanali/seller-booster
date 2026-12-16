"""Giriş ve yetki.

İki rol var:
- admin: veritabanındaki `users` tablosunda durur, her şeyi yapabilir.
- demo: veritabanında kullanıcısı yoktur, "Demo olarak gir" ile açılır, sadece okur.

Oturum, HttpOnly bir çerezdeki JWT'dir. Tarayıcıdaki JavaScript çerezi okuyamaz;
SameSite=Lax başka sitelerden gelen POST/DELETE isteklerine çerezin eklenmesini engeller.
"""

import hashlib
import hmac
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import cache

import jwt
from fastapi import HTTPException, Response

COOKIE_NAME = "sb_session"
TOKEN_TTL = timedelta(days=7)
ALGORITHM = "HS256"
PBKDF2_ITERATIONS = 600_000
ROLES = {"admin", "demo"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MIN_PASSWORD_LENGTH = 10

# Canlıda ortam değişkeni olarak verilir. Yoksa her açılışta rastgele üretilir:
# o zaman sunucu yeniden başlayınca herkes yeniden giriş yapar, güvenlik açığı olmaz.
_SECRET = os.environ.get("JWT_SECRET") or secrets.token_urlsafe(48)
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
DEMO_ENABLED = os.environ.get("DEMO_ENABLED", "1") == "1"


# ---------------------------------------------------------------- şifre

def hash_password(password: str) -> str:
    """Şifrenin kendisi saklanmaz. Rastgele tuz + 600 bin turluk PBKDF2-SHA256 özeti saklanır."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt_hex, digest_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


@cache
def dummy_hash() -> str:
    """Kullanıcı adı yoksa da aynı hesabı yapıp aynı sürede cevap vermek için.
    Böylece cevap süresinden "bu kullanıcı adı var mı" anlaşılmaz."""
    return hash_password(secrets.token_urlsafe(16))


# ---------------------------------------------------------------- token ve çerez

def issue_token(username: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": username, "role": role, "iat": now, "exp": now + TOKEN_TTL}
    return jwt.encode(payload, _SECRET, algorithm=ALGORITHM)


def read_token(token: str | None) -> dict | None:
    """Geçerli token ise {"username", "role"}, değilse None (süresi dolmuş, imzası bozuk, rol tanımsız)."""
    if not token:
        return None
    try:
        payload = jwt.decode(token, _SECRET, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return None
    if payload.get("role") not in ROLES or not payload.get("sub"):
        return None
    return {"username": payload["sub"], "role": payload["role"]}


def set_session_cookie(response: Response, username: str, role: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        issue_token(username, role),
        max_age=int(TOKEN_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=COOKIE_SECURE)


# ---------------------------------------------------------------- deneme sınırı

MAX_FAILURES = 5
FAILURE_WINDOW_SECS = 600
_failures: dict[str, list[float]] = {}
_failures_lock = threading.Lock()


def _recent_failures(key: str, now: float) -> list[float]:
    recent = [t for t in _failures.get(key, []) if now - t < FAILURE_WINDOW_SECS]
    _failures[key] = recent
    return recent


def check_login_allowed(username: str) -> None:
    """Sınır IP'ye değil kullanıcı adına göre: IP değiştirerek şifre denemek işe yaramaz."""
    key = username.lower()
    with _failures_lock:
        if len(_recent_failures(key, time.time())) >= MAX_FAILURES:
            raise HTTPException(status_code=429, detail="Çok fazla hatalı deneme. 10 dakika sonra tekrar dene.")


def record_failure(username: str) -> None:
    key = username.lower()
    with _failures_lock:
        _recent_failures(key, time.time()).append(time.time())


def clear_failures(username: str) -> None:
    with _failures_lock:
        _failures.pop(username.lower(), None)
