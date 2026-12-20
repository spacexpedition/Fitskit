"""fitskit accounts: email + password, required before fitskit can be used (window and terminal app).

New users create an account (sign up), returning users sign in. Accounts live in the app owner's
free Firebase project (Firebase Authentication, email/password), so one account works on every
computer, passwords are never seen or stored by fitskit, and "forgot password" emails work.
New accounts must confirm their email address (a link is emailed) before the first sign-in.

After signing in, fitskit remembers the account on this computer for SESSION_DAYS (only the
email, name and account id, in FITSKIT_HOME/account.json), so it then also works offline.

The Firebase project's Web API key is read from, in order: FITSKIT_FIREBASE_API_KEY, the file
auth_config.json next to this module (written by the installer build), or
FITSKIT_HOME/auth_config.json. It identifies the project; it is not a password.
auth_config.json may also hold "allowed_emails" / "allowed_domains" (only those may sign up and
sign in), "session_days" (0 = sign in at every start) and "require_verified_email" (default true).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

API = "https://identitytoolkit.googleapis.com/v1/accounts:"
SESSION_DAYS = 30
MIN_PASSWORD = 8
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    """Sign-up or sign-in failed; the message says why in plain words."""


@dataclass
class User:
    email: str
    name: str
    sub: str  # the account id
    signed_in: float  # unix time
    expires: float


# ------------------------------------------------------------------ settings --

def _home() -> Path:
    return Path(os.environ.get("FITSKIT_HOME") or Path.home() / ".fitskit")


def session_file() -> Path:
    return _home() / "account.json"


def client_config() -> dict | None:
    """The account settings ({"firebase_api_key": ..., ...}), or None if this copy has none set up."""
    key = os.environ.get("FITSKIT_FIREBASE_API_KEY")
    if key:
        return {"firebase_api_key": key}
    for p in (Path(__file__).with_name("auth_config.json"), _home() / "auth_config.json"):
        if p.exists():
            try:
                cfg = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise AuthError(f"can't read the account settings in {p}: {e}") from e
            if cfg.get("firebase_api_key"):
                return cfg
    return None


NOT_SET_UP = ("this copy of fitskit has no account service set up. Whoever built it must add the "
              "Firebase key (see 'Accounts' in RELEASING.md).")


def _cfg() -> dict:
    cfg = client_config()
    if cfg is None:
        raise AuthError(NOT_SET_UP)
    return cfg


# ------------------------------------------------------------------ sessions --

def current_user() -> User | None:
    """The signed-in user on this computer, or None (never signed in, signed out or expired)."""
    try:
        d = json.loads(session_file().read_text(encoding="utf-8"))
        user = User(**{k: d[k] for k in ("email", "name", "sub", "signed_in", "expires")})
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if user.expires <= time.time():
        return None
    try:
        cfg = client_config()
    except AuthError:
        cfg = None
    if cfg is not None and not allowed(user.email, cfg):
        return None
    return user


def allowed(email: str, cfg: dict) -> bool:
    emails = {e.lower() for e in cfg.get("allowed_emails", [])}
    domains = {d.lower().lstrip("@") for d in cfg.get("allowed_domains", [])}
    if not emails and not domains:
        return True
    email = email.lower()
    return email in emails or email.rsplit("@", 1)[-1] in domains


def save_session(email: str, name: str, sub: str, days: float | None = None) -> User:
    days = SESSION_DAYS if days is None else days
    now = time.time()
    # days == 0: valid for this run only (12 hours at most), so the next start asks again
    user = User(email=email, name=name or email, sub=sub, signed_in=now,
                expires=now + (days * 86400 if days != 0 else 12 * 3600))
    f = session_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    d = asdict(user)
    d["note"] = "fitskit sign-in: only your email, name and account id. Delete this file to sign out."
    d["once"] = days == 0
    f.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return user


def logout() -> bool:
    """Forget the sign-in on this computer. Returns True if someone was signed in."""
    f = session_file()
    if f.exists():
        f.unlink()
        return True
    return False


def end_run_session():
    """With session_days 0 ('sign in at every start'), forget the sign-in when the app closes."""
    try:
        if json.loads(session_file().read_text(encoding="utf-8")).get("once"):
            logout()
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------ the service --

MESSAGES = {
    "EMAIL_EXISTS": "there is already an account with this email. Sign in instead (or use 'Forgot password').",
    "EMAIL_NOT_FOUND": "wrong email or password",
    "INVALID_PASSWORD": "wrong email or password",
    "INVALID_LOGIN_CREDENTIALS": "wrong email or password",
    "USER_DISABLED": "this account has been switched off by the fitskit organiser",
    "TOO_MANY_ATTEMPTS_TRY_LATER": "too many tries; please wait a few minutes and try again",
    "INVALID_EMAIL": "that doesn't look like an email address",
    "MISSING_PASSWORD": "please type your password",
    "WEAK_PASSWORD": f"choose a longer password (at least {MIN_PASSWORD} characters)",
    "OPERATION_NOT_ALLOWED": ("email/password accounts are not switched on in the Firebase project "
                              "(Authentication > Sign-in method > Email/Password)"),
    "API_KEY_INVALID": "this copy of fitskit has a wrong account-service key; ask whoever built it",
}


def _post(method: str, data: dict) -> dict:
    """Call one Firebase Authentication REST method."""
    url = API + method + "?" + urllib.parse.urlencode({"key": _cfg()["firebase_api_key"]})
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            code = json.loads(e.read().decode())["error"]["message"]
        except Exception:
            code = str(e.code)
        key = code.split(" ")[0].split(":")[0]
        if "API key not valid" in code:
            key = "API_KEY_INVALID"
        raise AuthError(MESSAGES.get(key, f"the account service said: {code}")) from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise AuthError("can't reach the account service. Check the internet connection and try again "
                        f"(signing in needs internet once; after that fitskit works offline). [{e}]") from e


def _check_email(email: str, cfg: dict) -> str:
    email = (email or "").strip()
    if not EMAIL_RE.match(email):
        raise AuthError("that doesn't look like an email address")
    if not allowed(email, cfg):
        raise AuthError(f"{email} isn't on this fitskit's list of allowed accounts. Ask your organiser to add it.")
    return email


def sign_up(name: str, email: str, password: str) -> User | None:
    """Create an account. Returns the signed-in User, or None when the email must be confirmed
    first (a link has been emailed)."""
    cfg = _cfg()
    email = _check_email(email, cfg)
    name = (name or "").strip()
    if not name:
        raise AuthError("please type your name")
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(f"choose a longer password (at least {MIN_PASSWORD} characters)")
    r = _post("signUp", {"email": email, "password": password, "returnSecureToken": True})
    token = r["idToken"]
    _post("update", {"idToken": token, "displayName": name, "returnSecureToken": False})
    if cfg.get("require_verified_email", True):
        _post("sendOobCode", {"requestType": "VERIFY_EMAIL", "idToken": token})
        return None
    return save_session(email, name, r.get("localId", ""), cfg.get("session_days"))


def sign_in(email: str, password: str) -> User:
    cfg = _cfg()
    email = _check_email(email, cfg)
    if not password:
        raise AuthError("please type your password")
    r = _post("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})
    token = r["idToken"]
    info = _post("lookup", {"idToken": token}).get("users", [{}])[0]
    if cfg.get("require_verified_email", True) and not info.get("emailVerified"):
        try:
            _post("sendOobCode", {"requestType": "VERIFY_EMAIL", "idToken": token})
            again = " again"
        except AuthError:  # Firebase refuses a second email soon after the first; that link still works
            again = ""
        raise AuthError(f"please confirm your email first: we've sent a link to {email}{again} "
                        "(check the spam folder too), then sign in")
    name = info.get("displayName") or r.get("displayName") or email
    return save_session(email, name, r.get("localId", ""), cfg.get("session_days"))


def reset_password(email: str) -> None:
    """Email a 'choose a new password' link."""
    cfg = _cfg()
    email = _check_email(email, cfg)
    _post("sendOobCode", {"requestType": "PASSWORD_RESET", "email": email})
